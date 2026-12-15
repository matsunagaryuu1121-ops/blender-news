# RSSを集めて articles.json を作るスクリプト（標準ライブラリだけで動きます）
import json, re, urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

# ★ 集めたいRSSはここに足すだけでOK
FEEDS = [
    "https://www.blendernation.com/feed/",
    "https://www.blendernation.com/category/add-ons/feed/",
]
# 優先したい話題のキーワード（小文字で書く）
PRIORITY = ["model", "rig", "armature", "weight paint", "skin", "sculpt", "retopo", "uv", "mesh"]

def clean(text):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text or "")).strip()

articles = {}
for url in FEEDS:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "blender-news-app"})
        root = ET.fromstring(urllib.request.urlopen(req, timeout=30).read())
    except Exception as e:
        print("取得失敗:", url, e)
        continue
    for item in root.iter("item"):
        link = item.findtext("link", "").strip()
        title = clean(item.findtext("title"))
        summary = clean(item.findtext("description"))[:200]
        cats = [c.text for c in item.findall("category") if c.text]
        try:
            date = parsedate_to_datetime(item.findtext("pubDate")).isoformat()
        except Exception:
            continue
        blob = (title + " " + summary + " " + " ".join(cats)).lower()
        hits = [k for k in PRIORITY if k in blob]
        articles[link] = {"title": title, "link": link, "date": date,
                          "summary": summary, "tags": cats[:4],
                          "priority": len(hits) > 0}

result = sorted(articles.values(), key=lambda a: a["date"], reverse=True)[:100]
with open("articles.json", "w", encoding="utf-8") as f:
    json.dump(result, f, ensure_ascii=False, indent=1)
print(len(result), "件を保存しました")
