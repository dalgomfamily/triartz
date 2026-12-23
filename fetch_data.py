import os
import json
import re
from datetime import datetime, timezone, timedelta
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
    return re.sub(r"<[^>]+>", "", text or "").replace("&quot;", '"').replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")

def classify_news(title, desc):
    text = f"{title} {desc}"
    if any(k in text for k in ["트리아츠", "군포", "안양", "평촌", "인덕원", "당동"]):
        return "트리아츠·지역"
    if any(k in text for k in ["정부", "국토부", "산단공", "용도변경", "용도전환", "제도", "규제", "업종", "완화", "정책"]):
        return "정책·제도개선"
    return "시장·공실동향"

def fetch_naver_news(query="지식산업센터", display=10):
    client_id = os.environ.get("NAVER_CLIENT_ID")
    client_secret = os.environ.get("NAVER_CLIENT_SECRET")
    if not client_id or not client_secret:
        print("NAVER API 키가 설정되지 않아 기존 뉴스를 유지합니다.")
        return None

    url = "https://openapi.naver.com/v1/search/news.json"
    headers = {
        "X-Naver-Client-Id": client_id,
        "X-Naver-Client-Secret": client_secret,
    }
    params = {"query": query, "display": display, "sort": "date"}
    resp = requests.get(url, headers=headers, params=params, timeout=15)
    resp.raise_for_status()
    items = resp.json().get("items", [])

    results = []
    for item in items:
        title = strip_html(item.get("title", ""))
        desc = strip_html(item.get("description", ""))
        pub_date = item.get("pubDate", "")
        results.append({
            "category": classify_news(title, desc),
            "title": title,
            "summary": desc,
            "source": "네이버 뉴스",
            "date": pub_date[:16] if pub_date else NOW_STR[:10],
            "url": item.get("originallink") or item.get("link") or "#"
        })
    return results

def fetch_bok_base_rate():
    ecos_key = os.environ.get("ECOS_API_KEY")
    if not ecos_key:
        print("ECOS API 키가 설정되지 않아 기존 기준금리를 유지합니다.")
        return None

    # 한국은행 기준금리 (통계표코드 722Y001, 항목코드 0101000)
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
        news = fetch_naver_news("지식산업센터", display=12)
        if news:
            data["news"] = news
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
