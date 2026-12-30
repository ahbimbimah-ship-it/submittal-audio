import base64, json, os, pathlib, re, subprocess, time, urllib.request, wave

MODEL = "gemini-2.5-flash-preview-tts"
VOICE = "Leda"
KEY = os.environ["GEMINI_API_KEY"]
URL = ("https://generativelanguage.googleapis.com/v1beta/models/"
       f"{MODEL}:generateContent?key={KEY}")
OUT = pathlib.Path("docs")
ONLY = {k.strip() for k in os.environ.get("ONLY", "").split(",") if k.strip()}

NAMES = {"overview": "الملخص العام", "structural": "الستركشرال",
         "architectural": "الأركيتكتشرال", "mechanical": "الميكانيكال",
         "electrical": "الإلكتريكال"}

def num(x):
    try:
        f = float(x)
    except (TypeError, ValueError):
        return str(x)
    if f == int(f):
        return str(int(f))
    return f"{int(f)} ونص"


MONTHS_AR = {"january": "يناير", "february": "فبراير", "march": "مارس",
             "april": "أبريل", "may": "مايو", "june": "يونيو", "july": "يوليو",
             "august": "أغسطس", "september": "سبتمبر", "october": "أكتوبر",
             "november": "نوفمبر", "december": "ديسمبر", "(blank)": "من غير شهر",
             "jan": "يناير", "feb": "فبراير", "mar": "مارس", "apr": "أبريل",
             "jun": "يونيو", "jul": "يوليو", "aug": "أغسطس", "sep": "سبتمبر",
             "oct": "أكتوبر", "nov": "نوفمبر", "dec": "ديسمبر"}
MONTH_ORDER = list(MONTHS_AR.values())
def block_of(spec):
    t = spec.strip().lower()
    if t.startswith("str") or t.startswith("concrete"):
        return "ستركشرال"
    if t.startswith("arch") or t.startswith("finish") or t.startswith("masonry"):
        return "أركيتكتشرال"
    if t.startswith("mech"):
        return "ميكانيكال"
    if t.startswith("elec"):
        return "إلكتريكال"
    return t


def month_label(raw):
    t = str(raw).strip()
    low = t.lower()
    if not low or low in ("(blank)", "blank", "null"):
        return "من غير شهر"
    if low in MONTHS_AR:
        return MONTHS_AR[low]
    for name in MONTH_ORDER:
        pass
    for key, ar in MONTHS_AR.items():
        if len(key) > 3 and key in low:
            return ar
    for key in ("jan", "feb", "mar", "apr", "may", "jun",
                "jul", "aug", "sep", "oct", "nov", "dec"):
        if re.search(r"\b" + key, low):
            return MONTHS_AR[key]
    m = re.search(r"(20\d\d)[-/](\d{1,2})", t)
    if m:
        n = int(m.group(2))
        if 1 <= n <= 12:
            return MONTH_ORDER[n - 1]
    m = re.match(r"^(\d{1,2})[/-](\d{1,2})[/-]\d{4}", t)
    if m:
        n = int(m.group(2))
        if 1 <= n <= 12:
            return MONTH_ORDER[n - 1]
    return t


def months_sentence(raw):
    agg = {}
    for chunk in str(raw).split("|"):
        bits = chunk.split("~")
        if len(bits) != 4:
            continue
        spec, month, rem, dl = [b.strip() for b in bits]
        block = block_of(spec)
        if not block:
            continue
        try:
            rem_v, dl_v = float(rem), float(dl)
        except ValueError:
            continue
        label = month_label(month)
        key = (block, label)
        prev = agg.get(key, (0.0, 0.0))
        agg[key] = (prev[0] + rem_v, prev[1] + dl_v)
    if not agg:
        return ""
    rows = {}
    for (block, label), (rem_v, dl_v) in agg.items():
        if rem_v <= 0 and dl_v <= 0:
            continue
        rows.setdefault(block, []).append((label, rem_v, dl_v))
    if not rows:
        return ""
    out = []
    for block, items in rows.items():
        items.sort(key=lambda t: MONTH_ORDER.index(t[0]) if t[0] in MONTH_ORDER else 99)
        bits = []
        for label, rem_v, dl_v in items:
            parts = []
            if rem_v > 0:
                parts.append(f"{num(rem_v)} فاضل")
            if dl_v > 0:
                parts.append(f"{num(dl_v)} متأخر")
            bits.append(f"{label} " + " و".join(parts))
        out.append(f"{block}: " + "، و".join(bits))
    return "والتوزيع على الشهور — " + "؛ و".join(out) + "."


def overview_text(v, data):
    p = ["تقرير حالة الـ Submittals، والأرقام دي محدّثة من الداشبورد.",
         "الصفحة فيها أربع بلوكات، واحد لكل قسم: ستركشرال وأركيتكتشرال وميكانيكال وإلكتريكال. وكل بلوك فيه تلاتة: بار شهري بيقارن الإجمالي بالمتسلّم، ودونات بنسبة الإنجاز، ولوحة Lookahead Month بتقارن الفاضل بالمتأخر. هبدأ بالأرقام، وبعدها أشرح كل واحد معناه إيه."]
    if v.get("r"):
        p.append(f"فاضل {v['r']} بند لسه مفتوح ومستني يتقفل.")
    if v.get("n"):
        p.append(f"وفي {v['n']} بند كمان من غير Log Status، ودي أخطر خانة في التقرير، "
                 "لأن البند اللي من غير حالة مفيش طريقة نحسب بيها تأخيره، ولا نعرف هو واقف عند مين.")
    if v.get("po"):
        p.append(f"وفي {v['po']} بند مؤجل، يعني مستني قرار أو رد من حد تاني، "
                 "وده اللي بيخلّي الأرقام تفضل مكانها.")
    if v.get("d"):
        p.append(f"متوسط التأخير {num(v['d'])} يوم، يعني فيه بنود قاعدة فترة طويلة من غير ما تتحرك خطوة.")
    if v.get("mx"):
        p.append(f"وأطول تأخير وصل {num(v['mx'])} يوم.")
    if v.get("p"):
        p.append(f"نسبة الالتزام {num(v['p'])} في المية بس، ومعناها إن اللي بيتسلّم في ميعاده نسبة صغيرة، "
                 "والباقي كلّه بيعدّي وقته، وده رقم محتاج وقفة.")
    if v.get("s"):
        p.append(f"وعشان نقفل الفجوة دي، الإجراء المطلوب {v['s']} جلسات متابعة.")
    parts = [f"{NAMES[k]} {vv['r']} بند" for k, vv in data.items()
             if k in NAMES and k != "overview" and vv.get("r")]
    if parts:
        p.append("ولو بصينا على الأقسام واحدة واحدة، هتلاقي " + "، و".join(parts) + ".")
    ms = months_sentence(v.get("m", ""))
    if ms:
        p.append(ms)
    p.append("والقاعدة اللي ماشيين عليها: البند المتأخر مع 3 بنود أو أكتر لنفس المسؤول، "
             "جلسة واحدة. والمتأخر بند أو اتنين، تصعيد فردي. "
             "والبند اللي من غير حالة، نثبت حالته الأول قبل أي حساب.")
    return " ".join(p)


def section_text(key, v):
    p = [f"قسم {NAMES.get(key, key)}."]
    if v.get("t") and v.get("a"):
        p.append(f"إجمالي البنود {v['t']}، اتسلّم منها {v['a']}، وفاضل {v['t'] - v['a']} بند.")
    elif v.get("r"):
        p.append(f"فاضل فيه {v['r']} بند لسه مفتوح.")
    if v.get("n"):
        p.append(f"وفي {v['n']} بند كمان من غير Log Status، ودول لازم حالتهم تتثبت الأول، "
                 "لأن من غير الحالة مفيش تأخير يتحسب.")
    if v.get("po"):
        p.append(f"وفي {v['po']} بند مؤجل مستني قرار.")
    if v.get("d"):
        p.append(f"متوسط التأخير {num(v['d'])} يوم.")
    if v.get("mx"):
        p.append(f"وأطول تأخير {num(v['mx'])} يوم.")
    if v.get("p"):
        p.append(f"نسبة الالتزام {num(v['p'])} في المية.")
    if v.get("s"):
        p.append(f"والإجراء المطلوب {v['s']} جلسات.")
    if len(p) == 1:
        p.append("مفيش أرقام جديدة في القسم ده.")
    return " ".join(p)

def tts(text, out_mp3, tries=3):
    body = {
        "contents": [{"parts": [{"text": text}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": VOICE}}},
        },
    }
    for attempt in range(tries):
        try:
            req = urllib.request.Request(URL, data=json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=300) as r:
                d = json.loads(r.read())
            cands = d.get("candidates") or []
            if not cands or "content" not in cands[0]:
                print(f"  no audio, attempt {attempt + 1}: {json.dumps(d)[:200]}")
                time.sleep(10)
                continue
            pcm = base64.b64decode(cands[0]["content"]["parts"][0]["inlineData"]["data"])
            wav = out_mp3.with_suffix(".wav")
            with wave.open(str(wav), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(24000)
                w.writeframes(pcm)
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav),
                            "-b:a", "64k", str(out_mp3)], check=True)
            wav.unlink()
            return True
        except Exception as e:
            print(f"  error, attempt {attempt + 1}: {e}")
            time.sleep(10)
    return False

def main():
    OUT.mkdir(exist_ok=True)
    data = json.loads(pathlib.Path("numbers.json").read_text(encoding="utf-8"))
    failed = []
    first = True
    for key, vals in data.items():
        if ONLY and key not in ONLY:
            continue
        if not first:
            time.sleep(25)
        first = False
        text = overview_text(vals, data) if key == "overview" else section_text(key, vals)
        print(f"{key}: {len(text)} chars")
        if not tts(text, OUT / f"{key}.mp3"):
            failed.append(key)
    if failed:
        print("FAILED: " + ", ".join(failed))
        raise SystemExit(1)

main()
