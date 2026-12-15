# RSSを集める → 日本語に翻訳 → 新着を通知 → articles.json に保存
import json, os, re, time, urllib.error, urllib.request, urllib.parse
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

# ★ 集めたいRSS：(表示名, URL, アドオン専用フィードか)。足すだけでOK
FEEDS = [
    ("BlenderNation", "https://www.blendernation.com/feed/", False),
    ("BlenderNation", "https://www.blendernation.com/category/add-ons/feed/", True),
    ("Blender Developers", "https://code.blender.org/feed/", False),
]
# 優先したい話題（小文字の英語で書く）
PRIORITY = ["model", "rig", "armature", "weight paint", "skin", "sculpt", "retopo", "uv", "mesh"]
ADDON_WORDS = ["add-on", "addon", "add on", "plugin", "plug-in"]
NTFY_TOPIC = os.environ.get("NTFY_TOPIC", "")   # 通知用の合言葉（任意）
SITE_URL = os.environ.get("SITE_URL", "")
MAX_CALLS = 120
PAGES = int(os.environ.get("BACKFILL_PAGES", "1") or 1)   # 何ページ分さかのぼるか   # 1回の実行で翻訳する最大回数（残りは次回に回す）

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "blender-news-app"})
    return urllib.request.urlopen(req, timeout=30).read()

def clean(text):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text or "")).strip()

# --- 翻訳：Google翻訳（非公式）→ だめなら MyMemory に切り替える ---
google_ok, mymemory_ok = True, True

def translate(text):
    global google_ok, mymemory_ok
    q = urllib.parse.quote(text)
    if google_ok:
        try:
            data = json.loads(get("https://translate.googleapis.com/translate_a/single"
                                  f"?client=gtx&sl=en&tl=ja&dt=t&q={q}"))
            time.sleep(1.0)
            return "".join(p[0] for p in data[0] if p[0])
        except urllib.error.HTTPError as e:
            print("Google翻訳が使えません:", e, "→ MyMemoryに切り替えます")
            google_ok = False
        except Exception as e:
            print("翻訳失敗(Google):", e)
    if mymemory_ok:
        try:
            data = json.loads(get("https://api.mymemory.translated.net/get"
                                  f"?q={q}&langpair=en|ja"))
            out = data.get("responseData", {}).get("translatedText", "")
            time.sleep(0.5)
            if data.get("responseStatus") == 200 and out and "MYMEMORY WARNING" not in out:
                return out
            print("MyMemoryの1日の上限です。続きは次回に回します")
            mymemory_ok = False
        except Exception as e:
            print("翻訳失敗(MyMemory):", e)
            mymemory_ok = False
    return ""

try:
    old = {a["link"]: a for a in json.load(open("articles.json", encoding="utf-8"))}
except Exception:
    old = {}

# 各RSSの2ページ目以降は「?paged=2」のようにURLの後ろに付けて取る
targets = [(s, u if p == 1 else f"{u}?paged={p}", a) for s, u, a in FEEDS for p in range(1, PAGES + 1)]
cur = {}
for source, url, addon_feed in targets:
    try:
        root = ET.fromstring(get(url))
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
        is_addon = addon_feed or any(w in blob for w in ADDON_WORDS)
        if link in cur:
            cur[link]["is_addon"] = cur[link]["is_addon"] or is_addon
            continue
        prev = old.get(link, {})
        cur[link] = {
            "title": title, "link": link, "date": date, "summary": summary,
            "tags": cats[:4], "source": source, "is_addon": is_addon,
            "priority": any(k in blob for k in PRIORITY),
            "title_ja": prev.get("title_ja", ""), "summary_ja": prev.get("summary_ja", ""),
        }

# 翻訳：新しい記事から順に。タイトル → 概要の順で、足りない分だけ。
budget = MAX_CALLS
ordered = sorted(cur.values(), key=lambda a: a["date"], reverse=True)
for field, src in (("title_ja", "title"), ("summary_ja", "summary")):
    for a in ordered:
        if a[field] or not a[src]:
            continue
        if budget <= 0 or not (google_ok or mymemory_ok):
            break
        budget -= 1
        a[field] = translate(a[src])

# 新着通知（初回は大量に鳴らないよう、過去データがある時だけ）
new = sorted((a for l, a in cur.items() if l not in old), key=lambda a: not a["priority"])
if NTFY_TOPIC and old and new and PAGES == 1:   # 過去分の取り込み時は通知しない
    lines = ["・" + (a["title_ja"] or a["title"]) for a in new[:5]]
    body = {"topic": NTFY_TOPIC, "title": f"Blender新着 {len(new)}件",
            "message": "\n".join(lines), "click": SITE_URL}
    try:
        urllib.request.urlopen(urllib.request.Request(
            "https://ntfy.sh", data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"}), timeout=30)
    except Exception as e:
        print("通知失敗:", e)

result = sorted({**old, **cur}.values(), key=lambda a: a["date"], reverse=True)[:3000]
with open("articles.json", "w", encoding="utf-8") as f:
    json.dump(result, f, ensure_ascii=False, indent=1)
done = sum(1 for a in result if a.get("title_ja"))
print(f"{len(result)}件を保存、新着{len(new)}件、タイトル翻訳済み{done}件")
