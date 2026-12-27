"""يقترح فرصاً جديدة وتعديلات مواعيد باستخدام Gemini + بحث جوجل. المراجعة البشرية قبل الدمج."""
import datetime, json, os, re, urllib.request

MODEL = "gemini-2.5-flash-lite"  # لو الموديل اتوقف، غيّر الاسم هنا
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
FIELDS = ["id", "type", "title", "deadline", "deadlineLabel", "location", "entryFee",
          "awardOrFunding", "categories", "eligibility", "url"]

def ask(prompt):
    req = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent",
        data=json.dumps({"contents": [{"parts": [{"text": prompt}]}],
                         "tools": [{"google_search": {}}]}).encode(),
        headers={"Content-Type": "application/json", "x-goog-api-key": os.environ["GEMINI_API_KEY"]})
    with urllib.request.urlopen(req, timeout=180) as r:
        parts = json.load(r)["candidates"][0]["content"]["parts"]
    text = "".join(p.get("text", "") for p in parts)
    return json.loads(text[text.index("{"):text.rindex("}") + 1])

def alive(url):
    if not str(url).startswith("https://"):
        return False
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        urllib.request.urlopen(req, timeout=30)
        return True
    except urllib.error.HTTPError as e:
        return e.code in (401, 403, 429)  # الموقع موجود لكنه يمنع البوتات
    except Exception:
        return False

def future(d, today):
    try:
        return bool(DATE.match(str(d))) and datetime.date.fromisoformat(d) > today
    except ValueError:
        return False

def merge(items, reply, today, check=alive):
    by_id = {i["id"]: i for i in items}
    urls = {i["url"].rstrip("/") for i in items}
    log = []
    for c in reply.get("changes", []):
        it = by_id.get(c.get("id"))
        if it and future(c.get("deadline"), today) and c["deadline"] != it["deadline"] and check(c.get("source")):
            log.append(f"- تعديل **{it['title']}**: {it['deadline']} ← {c['deadline']} ([المصدر]({c['source']}))")
            it.update(deadline=c["deadline"], deadlineLabel=str(c.get("deadlineLabel") or c["deadline"]), status="open")
            it.pop("opens", None)
    for n in reply.get("new", []):
        if not all(isinstance(n.get(f), str) and n[f] for f in FIELDS):
            continue
        if (not re.match(r"^[a-z0-9-]+$", n["id"]) or n["id"] in by_id or n["url"].rstrip("/") in urls
                or n["type"] not in ("festival", "grant") or not future(n["deadline"], today) or not check(n["url"])):
            continue
        item = {f: n[f] for f in FIELDS}
        item.update(status="open", isFree=n.get("isFree") is True, officialSite=n["url"], email="",
                    stages=[x for x in n.get("stages", []) if x in ("dev", "prod", "post", "completed")] or ["completed"],
                    requirements=["أضيفت آلياً — راجع الشروط على الموقع الرسمي."])
        if n["deadline"][5:7] >= "06" and n["deadline"].startswith("2027"):
            item["half"] = "h2"
        items.append(item)
        by_id[item["id"]] = item
        log.append(f"- جديد: **{item['title']}** — {item['deadline']} ([الرابط]({item['url']}))")
    return log

def main():
    today = datetime.date.today()
    raw = open("data.js", encoding="utf-8").read()
    items = json.loads(raw[raw.index("window.ITEMS = ") + 15:].strip().rstrip(";"))
    known = [{k: i[k] for k in ("id", "title", "deadline", "url")} for i in items]
    prompt = f"""تاريخ اليوم {today}. ابحث على الويب لطلبة إخراج سينمائي في مصر.
1) فرص جديدة (مهرجانات ومنح وورش) يحق للمصريين التقديم عليها، موعدها لم يمر، وغير موجودة في القائمة. بحد أقصى 8.
2) مواعيد تغيرت أو أُعلنت لدورة جديدة لعناصر في القائمة.
اعتمد على المواقع الرسمية فقط ولا تخمّن أي تاريخ أو رابط. أعد JSON فقط بهذا الشكل:
{{"new":[{{"id":"latin-slug","type":"festival|grant","title":"","deadline":"YYYY-MM-DD","deadlineLabel":"","location":"","entryFee":"","awardOrFunding":"","categories":"","eligibility":"","url":"https://","isFree":false,"stages":["dev|prod|post|completed"]}}],
"changes":[{{"id":"","deadline":"YYYY-MM-DD","deadlineLabel":"","source":"https://"}}]}}
القائمة: {json.dumps(known, ensure_ascii=False)}"""
    log = merge(items, ask(prompt), today)
    if not log:
        print("لا جديد")
        return
    open("data.js", "w", encoding="utf-8").write(
        f'window.UPDATED = "{today}";\nwindow.ITEMS = ' + json.dumps(items, ensure_ascii=False, indent=1) + ";\n")
    open("summary.md", "w", encoding="utf-8").write("راجع كل رابط قبل الدمج:\n\n" + "\n".join(log))

if __name__ == "__main__":
    main()
