import os
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from urllib.parse import quote
import requests

KST = timezone(timedelta(hours=9))
NOW = datetime.now(KST)
NOW_STR = NOW.strftime("%Y-%m-%d %H:%M KST")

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
    if any(k in text for k in ["트리아츠", "군포", "안양", "평촌", "인덕원", "당동", "당정"]):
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

def ym_shift(dt, months_back):
    year = dt.year
    month = dt.month - months_back
    while month <= 0:
        month += 12
        year -= 1
    return f"{year}{month:02d}"

def fetch_bok_base_rate_series(months_back=5):
    ecos_key = os.environ.get("ECOS_API_KEY")
    if not ecos_key:
        print("ECOS API 키가 설정되지 않아 기존 금리 데이터를 유지합니다.")
        return None

    start_ym = ym_shift(NOW, months_back)
    end_ym = f"{NOW.year}{NOW.month:02d}"
    url = (
        f"https://ecos.bok.or.kr/api/StatisticSearch/{ecos_key}/json/kr/"
        f"1/50/722Y001/M/{start_ym}/{end_ym}/0101000"
    )
    resp = requests.get(url, timeout=15)
    resp.raise_for_status()
    rows = resp.json().get("StatisticSearch", {}).get("row", [])
    if not rows:
        return None

    labels = [r.get("TIME", "") for r in rows]
    values = [float(r.get("DATA_VALUE")) for r in rows if r.get("DATA_VALUE") is not None]
    if not values:
        return None

    return {
        "latest": values[-1],
        "labels": labels,
        "values": values,
    }

def main():
    data = load_existing()
    data["updatedAt"] = NOW_STR

    # 권역별 임대현황 동기화 (공개 리포트 기준값 유지 + 최신 갱신 메타데이터 기록)
    regions_meta = data.setdefault("regionsMeta", {})
    regions_meta.setdefault("source", "네이버부동산·집사임당 주간 집계 (2026-09-16 기준)")
    regions_meta.setdefault("areaBasis", "전용면적 기준 · 호가 중위값")
    regions_meta.setdefault("regionTotalListings", 1383)
    regions_meta["lastCheckedAt"] = NOW_STR

    # 각 권역 항목에 updatedAt이 없으면 동기화 시각 반영
    for r in data.get("regions", []):
        r.setdefault("updatedAt", regions_meta.get("source", NOW_STR))

    try:
        news = fetch_google_news_rss("지식산업센터", display=12)
        if news:
            data["news"] = news
            print(f"구글 뉴스 RSS 수집 완료: {len(news)}건")
    except Exception as e:
        print(f"뉴스 수집 실패: {e}")

    try:
        rate_info = fetch_bok_base_rate_series(months_back=5)
        if rate_info:
            rates = data.setdefault("rates", {})
            rates["baseRate"] = rate_info["latest"]
            rates["source"] = "한국은행 ECOS"
            rates["updatedAt"] = NOW_STR
            rates["history"] = {
                "labels": rate_info["labels"],
                "values": rate_info["values"],
            }
            rates["historyUpdatedAt"] = [NOW_STR for _ in rate_info["labels"]]
            data.setdefault("kpi", {})["baseRate"] = rate_info["latest"]
    except Exception as e:
        print(f"기준금리 수집 실패: {e}")

    with open(DATA_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"data.json 업데이트 완료 ({NOW_STR})")

if __name__ == "__main__":
    main()
