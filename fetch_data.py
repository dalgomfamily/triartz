import os
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from urllib.parse import quote
import requests

KST = timezone(timedelta(hours=9))
NOW_STR = datetime.now(KST).strftime("%Y-%m-%d %H:%M KST")

DATA_PATH = "data.json"

def load_existing():
    if os.path.exists(DATA_PATH):
        with open(DATA_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

def strip_html(text):
    return re.sub(r"<[^>]+>", "", text or "").replace("&quot;", '"').replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").strip()

def classify_news(title, desc):
    text = f"{title} {desc}"
    if any(k in text for k in ["트리아츠", "군포", "안양", "평촌", "인덕원", "당동"]):
        return "트리아츠·지역"
    if any(k in text for k in ["정부", "국토부", "산단공", "용도변경", "용도전환", "제도", "규제", "업종", "완화", "정책"]):
        return "정책·제도개선"
    return "시장·공실동향"

def fetch_google_news_rss(query="지식산업센터", display=12):
    encoded_query = quote(query)
    url = f"https://news.google.com/rss/search?q={encoded_query}&hl=ko&gl=KR&ceid=KR:ko"
    resp = requests.get(url, timeout=15, headers={"User-Agent": "Mozilla/5.0"})
    resp.raise_for_status()

    root = ET.fromstring(resp.content)
    items = root.findall(".//item")[:display]

    results = []
    for item in items:
        raw_title = item.findtext("title") or ""
        source_el = item.find("source")
        source = source_el.text if source_el is not None and source_el.text else "구글 뉴스"

        if " - " in raw_title and source in raw_title:
            title = raw_title.rsplit(" - ", 1)[0].strip()
        else:
            title = raw_title.strip()

        desc = strip_html(item.findtext("description") or "")
        pub_date = item.findtext("pubDate") or ""
        link = item.findtext("link") or "#"
        date_str = pub_date[:16] if pub_date else NOW_STR[:10]

        results.append({
            "category": classify_news(title, desc),
            "title": title,
            "summary": desc if desc else f"{source} 기사 보기",
            "source": source,
            "date": date_str,
            "url": link
        })
    return results

def fetch_bok_base_rate():
    ecos_key = os.environ.get("ECOS_API_KEY")
    if not ecos_key:
        print("ECOS API 키가 설정되지 않아 기존 기준금리를 유지합니다.")
        return None

    url = f"https://ecos.bok.or.kr/api/StatisticSearch/{ecos_key}/json/kr/1/1/722Y001/M/202501/202712/0101000"
    resp = requests.get(url, timeout=15)
    resp.raise_for_status()
    rows = resp.json().get("StatisticSearch", {}).get("row", [])
    if rows:
        latest = rows[-1]
        return float(latest.get("DATA_VALUE"))
    return None

def main():
    data = load_existing()
    data["updatedAt"] = NOW_STR

    try:
        news = fetch_google_news_rss("지식산업센터", display=12)
        if news:
            data["news"] = news
            print(f"구글 뉴스 RSS 수집 완료: {len(news)}건")
    except Exception as e:
        print(f"뉴스 수집 실패: {e}")

    try:
        base_rate = fetch_bok_base_rate()
        if base_rate is not None:
            data.setdefault("rates", {})["baseRate"] = base_rate
    except Exception as e:
        print(f"기준금리 수집 실패: {e}")

    with open(DATA_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"data.json 업데이트 완료 ({NOW_STR})")

if __name__ == "__main__":
    main()
