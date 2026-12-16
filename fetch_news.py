#!/usr/bin/env python3
"""
香港仔新聞聚合網 - 每小時自動抓取腳本 (零外部依賴，直接使用 Python 標準庫)
支援：
- 香港仔及全區 24 條街道關鍵字
- 直接抓取東網港聞 https://hk.on.cc/hk/news/index.html
- 香港01、星島日報及東網專屬 RSS 追蹤
- 自動過濾地產樓市及馬經新聞
"""

import datetime
import email.utils
import hashlib
import html
import json
import os
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

TRACKED_KEYWORDS = [
    "香港仔",
    "香港仔大道", "香港仔海傍道", "香港仔海旁道", "香港仔舊大街", "香港仔水塘道", "香港仔隧道",
    "成都道", "東勝道", "湖南街", "湖北街", "南寧街", "西安街", "奉天街", "洛陽街", "崇文街",
    "漁暉道", "漁光道", "貝璐道", "觀海徑", "石排灣道", "魚市場道", "漁歌街", "漁利街", "漁豐街", "漁獲街",
]

EXCLUDE_REGEX = re.compile(
    r"racing\.on\.cc|馬經|派彩|試閘|跳兩段|草閘|孖Ｔ|三Ｔ|"
    r"地產|樓市|新盤|樓盤|呎價|示範單位|招標發售|連沽|套現|成交價|置業|按揭|搵樓|私宅|豪宅|二手樓|銀主盤|實呎|建呎|收票|開價|"
    r"real estate|property market|flat sales",
    re.IGNORECASE,
)

HK_TZ = datetime.timezone(datetime.timedelta(hours=8))

ONCC_NEWS_INDEX = "https://hk.on.cc/hk/news/index.html"

RSS_FEEDS = [
    "https://news.google.com/rss/search?q=" + urllib.parse.quote('"香港仔"') + "&hl=zh-HK&gl=HK&ceid=HK:zh-Hant",
    "https://news.google.com/rss/search?q=" + urllib.parse.quote('("香港仔" OR "石排灣道" OR "香港仔隧道" OR "香港仔大道") site:hk01.com') + "&hl=zh-HK&gl=HK&ceid=HK:zh-Hant",
    "https://news.google.com/rss/search?q=" + urllib.parse.quote('("香港仔" OR "石排灣道" OR "香港仔隧道" OR "香港仔大道") site:hk.on.cc -site:racing.on.cc') + "&hl=zh-HK&gl=HK&ceid=HK:zh-Hant",
    "https://news.google.com/rss/search?q=" + urllib.parse.quote('("香港仔" OR "石排灣道" OR "香港仔隧道") (site:std.stheadline.com OR site:stheadline.com)') + "&hl=zh-HK&gl=HK&ceid=HK:zh-Hant",
    "https://news.google.com/rss/search?q=" + urllib.parse.quote('"香港仔大道" OR "香港仔海傍道" OR "香港仔舊大街" OR "香港仔水塘道" OR "香港仔隧道" OR "石排灣道" OR "成都道" OR "東勝道"') + "&hl=zh-HK&gl=HK&ceid=HK:zh-Hant",
    "https://news.google.com/rss/search?q=" + urllib.parse.quote('"湖南街" OR "湖北街" OR "南寧街" OR "西安街" OR "奉天街" OR "洛陽街" OR "崇文街" OR "漁暉道" OR "漁光道" OR "貝璐道" OR "觀海徑" OR "魚市場道" OR "漁豐街"') + "&hl=zh-HK&gl=HK&ceid=HK:zh-Hant",
    "https://rthk.hk/rthk/news/rss/c_expressnews_clocal.xml",
]


def infer_outlet(source_name: str, link: str):
    text = f"{source_name} {link}".lower()
    if "racing.on.cc" in text:
        return None
    if "hk01" in text or "香港01" in text:
        return "hk01"
    if "mingpao" in text or "明報" in text:
        return "mingpao"
    if "tvb" in text or "無綫" in text:
        return "tvb"
    if "now.com" in text or "now新聞" in text or "now 新聞" in text:
        return "now"
    if "rthk" in text or "香港電台" in text:
        return "rthk"
    if "on.cc" in text or "東網" in text:
        return "oncc"
    if "std.stheadline" in text or "singtaousa" in text or "星島日報" in text:
        return "singtaodaily"
    if "stheadline" in text or "星島" in text:
        return "singtao"
    if "881903" in text or "商業電台" in text or "商台" in text:
        return "881903"
    if "inmedia" in text or "獨立媒體" in text:
        return "inmedia"
    if "scmp" in text or "south china morning post" in text or "南華早報" in text:
        return "scmp"
    return None


def infer_category(title: str) -> str:
    if re.search(r"交通|隧道|巴士|塞車|封閉|撞|車禍", title):
        return "交通"
    if re.search(r"避風塘|規劃|擴建|重建|城市大腦|遊艇|片區|工務", title):
        return "基建／規劃"
    return "突發／社會"


def strip_html(raw: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw or "")
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def parse_pub_date(raw: str) -> datetime.datetime:
    if raw:
        try:
            dt = email.utils.parsedate_to_datetime(raw)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=datetime.timezone.utc)
            return dt.astimezone(HK_TZ)
        except Exception:
            pass
    return datetime.datetime.now(HK_TZ)


def fetch_oncc_hk_news():
    """直接抓取東網港聞首頁 (https://hk.on.cc/hk/news/index.html) 及內嵌最新港聞連結"""
    req = urllib.request.Request(
        ONCC_NEWS_INDEX,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/128.0 Safari/537.36",
            "Accept-Language": "zh-HK,zh-TW;q=0.9,zh;q=0.8",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        page_html = resp.read().decode("utf-8", errors="ignore")

    results = []
    seen_urls = set()
    now_dt = datetime.datetime.now(HK_TZ)

    # 匹配東網港聞文章連結與標題 (<a href="/hk/bkn/cnt/news/..." ...>標題</a>)
    pattern = re.compile(
        r'<a[^>]+href=["\']((?:https?://hk\.on\.cc)?/hk/bkn/cnt/news/[^"\']+\.html)["\'][^>]*>(.*?)</a>',
        re.IGNORECASE | re.DOTALL,
    )
    for match in pattern.finditer(page_html):
        href, raw_title = match.group(1), match.group(2)
        title = strip_html(raw_title)
        if not title or len(title) < 6:
            continue
        full_url = href if href.startswith("http") else f"https://hk.on.cc{href}"
        if full_url in seen_urls:
            continue
        seen_urls.add(full_url)

        if not (any(k in title for k in TRACKED_KEYWORDS) or "aberdeen" in title.lower()):
            continue
        if EXCLUDE_REGEX.search(f"{title} {full_url}"):
            continue

        # 嘗試從 URL 解析日期時間 (例：bkn-20261208153000...)
        m_dt = re.search(r"bkn-(\d{4})(\d{2})(\d{2})(\d{2})(\d{2})", full_url)
        if m_dt:
            try:
                dt = datetime.datetime(
                    int(m_dt.group(1)), int(m_dt.group(2)), int(m_dt.group(3)),
                    int(m_dt.group(4)), int(m_dt.group(5)), tzinfo=HK_TZ,
                )
            except Exception:
                dt = now_dt
        else:
            dt = now_dt

        item_id = f"oncc-{hashlib.md5(full_url.encode('utf-8')).hexdigest()[:10]}"
        results.append({
            "id": item_id,
            "outletId": "oncc",
            "title": title,
            "summary": "來自東網港聞即時新聞，點擊前往原網頁閱讀完整報道內容。",
            "category": infer_category(title),
            "publishedAt": dt.strftime("%Y-%m-%d %H:%M"),
            "timestamp": int(dt.timestamp() * 1000),
            "url": full_url,
        })
    return results


def fetch_feed(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 AberdeenNewsBot/1.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        xml_bytes = resp.read()
    root = ET.fromstring(xml_bytes)
    results = []
    for item in root.findall(".//item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        desc = strip_html(item.findtext("description") or "")
        pub_raw = (item.findtext("pubDate") or "").strip()
        source_el = item.find("source")
        source_name = (source_el.text or "").strip() if source_el is not None else ""
        if "rthk.hk" in url:
            source_name = "香港電台"

        if not source_name and " - " in title:
            parts = title.rsplit(" - ", 1)
            title, source_name = parts[0].strip(), parts[1].strip()
        elif source_name and title.endswith(f" - {source_name}"):
            title = title[: -len(f" - {source_name}")].strip()

        combined = f"{title} {desc} {link}"
        if not (any(k in combined for k in TRACKED_KEYWORDS) or "aberdeen" in combined.lower()):
            continue
        if EXCLUDE_REGEX.search(combined):
            continue

        outlet_id = infer_outlet(source_name, link)
        if not outlet_id:
            continue

        dt = parse_pub_date(pub_raw)
        item_id = f"{outlet_id}-{hashlib.md5((link or title).encode('utf-8')).hexdigest()[:10]}"
        results.append({
            "id": item_id,
            "outletId": outlet_id,
            "title": title,
            "summary": desc[:160] if desc else "點擊前往原傳媒網站閱讀完整報道內容。",
            "category": infer_category(title),
            "publishedAt": dt.strftime("%Y-%m-%d %H:%M"),
            "timestamp": int(dt.timestamp() * 1000),
            "url": link,
        })
    return results


def main():
    existing = []
    if os.path.exists("news.json"):
        try:
            with open("news.json", "r", encoding="utf-8") as f:
                data = json.load(f)
                existing = data.get("items", []) if isinstance(data, dict) else data
        except Exception:
            existing = []

    merged = {}
    for item in existing:
        if not EXCLUDE_REGEX.search(f"{item.get('title', '')} {item.get('summary', '')} {item.get('url', '')}"):
            key = item.get("url") or item.get("title")
            merged[key] = item

    new_count = 0

    # 1. 直接抓取東網港聞首頁 https://hk.on.cc/hk/news/index.html
    try:
        for item in fetch_oncc_hk_news():
            key = item["url"] or item["title"]
            if key not in merged:
                merged[key] = item
                new_count += 1
    except Exception as exc:
        print(f"[WARN] Failed {ONCC_NEWS_INDEX}: {exc}")

    # 2. 抓取各傳媒 RSS 與 Google News 專屬查詢
    for feed_url in RSS_FEEDS:
        try:
            for item in fetch_feed(feed_url):
                key = item["url"] or item["title"]
                if key not in merged:
                    merged[key] = item
                    new_count += 1
        except Exception as exc:
            print(f"[WARN] Failed {feed_url}: {exc}")

    items = sorted(merged.values(), key=lambda x: x.get("timestamp", 0), reverse=True)[:150]
    now_str = datetime.datetime.now(HK_TZ).strftime("%Y-%m-%d %H:%M:%S")
    with open("news.json", "w", encoding="utf-8") as f:
        json.dump({"updatedAt": now_str, "items": items}, f, ensure_ascii=False, indent=2)
    print(f"Done: {len(items)} total articles ({new_count} newly added) at {now_str}")


if __name__ == "__main__":
    main()
