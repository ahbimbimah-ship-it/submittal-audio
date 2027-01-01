import base64, json, os, pathlib, re, subprocess, time, urllib.request, wave

MODEL = "gemini-2.5-flash-preview-tts"
VOICE = "Leda"
STYLE = ("Read the following out loud as a calm, professional business report. "
         "Use a steady medium pace, slightly slower than normal, and keep exactly the same "
         "pace, rhythm and tone from the first sentence to the last. "
         "Do not speed up, do not slow down, do not raise or drop your energy at any point. "
         "Put a short pause between sentences and a slightly longer pause before each block. "
         "Pronounce the English terms clearly and professionally. "
         "Do not read this instruction.\n\n")
TEMPO = "0.93"
KEY = os.environ["GEMINI_API_KEY"]
URL = ("https://generativelanguage.googleapis.com/v1beta/models/"
       f"{MODEL}:generateContent?key={KEY}")
OUT = pathlib.Path("docs")
ONLY = {k.strip() for k in os.environ.get("ONLY", "").split(",") if k.strip()}

NAMES = {"overview": "الملخص العام", "structural": "الستركشرال",
         "architectural": "الأركيتكتشرال", "mechanical": "الميكانيكال",
         "electrical": "الإلكتريكال"}
ORDER = ["overview", "structural", "architectural", "mechanical", "electrical"]
BLOCK = {"structural": "ستركشرال", "architectural": "أركيتكتشرال",
         "mechanical": "ميكانيكال", "electrical": "إلكتريكال"}

MONTHS_AR = {"january": "يناير", "february": "فبراير", "march": "مارس",
             "april": "أبريل", "may": "مايو", "june": "يونيو", "july": "يوليو",
             "august": "أغسطس", "september": "سبتمبر", "october": "أكتوبر",
             "november": "نوفمبر", "december": "ديسمبر", "(blank)": "من غير شهر",
             "jan": "يناير", "feb": "فبراير", "mar": "مارس", "apr": "أبريل",
             "jun": "يونيو", "jul": "يوليو", "aug": "أغسطس", "sep": "سبتمبر",
             "oct": "أكتوبر", "nov": "نوفمبر", "dec": "ديسمبر"}
MONTH_ORDER = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو",
               "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر", "من غير شهر"]


def num(x):
    try:
        f = float(x)
    except (TypeError, ValueError):
        return str(x)
    if f == int(f):
        return str(int(f))
    return f"{int(f)} ونص"


def block_of(spec):
    t = str(spec).strip().lower()
    if t.startswith("str") or t.startswith("concrete"):
        return "ستركشرال"
    if t.startswith("arch") or t.startswith("finish") or t.startswith("masonry"):
        return "أركيتكتشرال"
    if t.startswith("mech"):
        return "ميكانيكال"
    if t.startswith("elec"):
        return "إلكتريكال"
    return str(spec).strip()


def month_label(raw):
    t = str(raw).strip()
    low = t.lower()
    if not low or low in ("(blank)", "blank", "null", "none"):
        return "من غير شهر"
    if low in MONTHS_AR:
        return MONTHS_AR[low]
    for key, ar in MONTHS_AR.items():
        if len(key) > 3 and key in low:
            return ar
    for key in ("jan", "feb", "mar", "apr", "may", "jun",
                "jul", "aug", "sep", "oct", "nov", "dec"):
        if re.search(r"\b" + key, low):
            return MONTHS_AR[key]
    m = re.search(r"(20\d\d)[-/?](\d{1,2})", t)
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


def months_block(raw, wanted=None):
    agg = {}
    for chunk in str(raw).split("|"):
        bits = chunk.split("~")
        if len(bits) != 4:
            continue
        spec, month, rem, dl = [b.strip() for b in bits]
        block = block_of(spec)
        if wanted and block != wanted:
            continue
        try:
            rem_v, dl_v = float(rem), float(dl)
        except ValueError:
            continue
        key = (block, month_label(month))
        prev = agg.get(key, (0.0, 0.0))
        agg[key] = (prev[0] + rem_v, prev[1] + dl_v)
    rows = {}
    for (block, label), (rem_v, dl_v) in agg.items():
        if rem_v <= 0 and dl_v <= 0:
            continue
        rows.setdefault(block, []).append((label, rem_v, dl_v))
    return rows


def months_sentence_mm(raw):
    """Parse the flow's "MM=value|MM=value" month string into a sentence."""
    if not isinstance(raw, str) or "=" not in raw:
        return ""
    agg = {}
    for chunk in raw.split("|"):
        if "=" not in chunk:
            continue
        mk, mv = chunk.split("=", 1)
        mk = str(mk).strip()
        mv = str(mv).strip()
        if not mk or not mv:
            continue
        try:
            mi = int(mk[:2])
            dv = float(mv)
        except (TypeError, ValueError):
            continue
        if dv <= 0 or mi not in MONTHS_AR_FULL:
            continue
        agg[mi] = agg.get(mi, 0.0) + dv
    if not agg:
        return ""
    items = sorted(agg.items())
    listing = "، و".join(f"{MONTHS_AR_FULL[mi]} {num(dv)}" for mi, dv in items)
    return f"والـ Delay موزّع على الشهور كده: {listing}."


def months_sentence(raw, wanted=None):
    rows = months_block(raw, wanted)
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


def change_sentence(key, v, prev):
    old = prev.get(key) or {}
    bits = []
    for field, label in (("r", "الفاضل"), ("d", "متوسط التأخير"), ("p", "نسبة الالتزام")):
        a, b = v.get(field), old.get(field)
        if a is None or b is None:
            continue
        try:
            a_f, b_f = float(a), float(b)
        except (TypeError, ValueError):
            continue
        if a_f == b_f:
            bits.append(f"{label} زي آخر مرة")
        elif a_f > b_f:
            bits.append(f"{label} زاد من {num(b_f)} لـ {num(a_f)}")
        else:
            bits.append(f"{label} نزل من {num(b_f)} لـ {num(a_f)}")
    if not bits:
        return ""
    return "ومقارنة بآخر تحديث: " + "، و".join(bits) + "."


MONTHS_AR_FULL = {1: "يناير", 2: "فبراير", 3: "مارس", 4: "أبريل", 5: "مايو", 6: "يونيو",
                  7: "يوليو", 8: "أغسطس", 9: "سبتمبر", 10: "أكتوبر", 11: "نوفمبر", 12: "ديسمبر"}


def ar_date(raw):
    """Turn 2026-12-31T00:00:00 / 2026-12-31 / 31/12/2026 into "31 ديسمبر 2026"."""
    s = str(raw or "").strip()
    if not s:
        return ""
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        return f"{d} {MONTHS_AR_FULL.get(mo, mo)} {y}"
    m = re.match(r"^(\d{1,2})[/-](\d{1,2})[/-](\d{4})", s)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        return f"{d} {MONTHS_AR_FULL.get(mo, mo)} {y}"
    return s


def overview_text(v, data, prev):
    head = ("هاي، أنا ليزا. هتكلم معاك عن Progress Engineering، ACC Project Performance Insights Dashboard.")
    when = ar_date(v.get("lu"))
    if when:
        head += f" والأرقام دي محدّثة بتاريخ {when}."
    else:
        head += " والأرقام دي آخر تحديث من الداشبورد."
    p = [head,
         "الصفحة فيها أربع KPI blocks، واحد لكل discipline: Structural وArchitectural وMechanical وElectrical.",
         "وكل block فيه تلات visualizations: Bar Chart، وDonut، وLookahead Month panel.",
         "الـ Bar Chart بيقارن الـ Total بالـ Actual شهر بشهر، الأزرق Total والأخضر Actual، "
         "والفرق بينهم هو الـ Remaining اللي بيتجمّع مع كل شهر.",
         "الـ Donut بيعرض الـ Total والـ Actual والـ Remaining، والنسبة اللي في النص هي الـ Actual من الـ Total.",
         "والـ Lookahead Month بيقارن الـ Remaining بالـ Delay شهر بشهر، الرمادي Remaining والأحمر Delay.",
         "دلوقتي أرقام كل block."]
    order = [("structural", "Structural"), ("architectural", "Architectural"),
             ("mechanical", "Mechanical"), ("electrical", "Electrical")]
    for key, name in order:
        vv = data.get(key) or {}
        t, a, r = vv.get("t"), vv.get("a"), vv.get("r")
        dl = vv.get("dl")
        if t is None or a is None:
            continue
        if r is None:
            r = t - a
        line = f"{name}: Total {num(t)}، وActual {num(a)}، وRemaining {num(r)}."
        try:
            tf, af, rf = float(t), float(a), float(r)
            if tf > 0:
                line += f" يعني Actual {round(af / tf * 100, 2)} وRemaining {round(rf / tf * 100, 2)} في المية."
        except (TypeError, ValueError):
            pass
        if dl is not None:
            line += f" والـ Delay {num(dl)}"
            try:
                tf2, df = float(t), float(dl)
                if tf2 > 0:
                    line += f"، يعني {round(df / tf2 * 100, 2)} في المية من الـ Total."
                else:
                    line += "."
            except (TypeError, ValueError):
                line += "."
        p.append(line)
    worst = []
    for key, name in order:
        vv = data.get(key) or {}
        t, r, dl = vv.get("t"), vv.get("r"), vv.get("dl")
        try:
            tf = float(t)
        except (TypeError, ValueError):
            continue
        if tf <= 0:
            continue
        pr = None if r is None else float(r) / tf * 100
        pd = None if dl is None else float(dl) / tf * 100
        worst.append((name, pr, pd, dl))
    ds = [w for w in worst if w[2] is not None]
    if ds:
        wk = max(ds, key=lambda x: x[2])
        w = wk
        p.append(f"وأكتر قسم فيه مشكلة هو {w[0]}، لأن نسبة الـ Delay فيه أعلى واحدة: "
                 f"{num(w[3])} بند، يعني {round(w[2], 2)} في المية من التوتال.")
        mkey = {"Structural": "structural", "Architectural": "architectural",
                "Mechanical": "mechanical", "Electrical": "electrical"}.get(w[0])
        mraw = (data.get(mkey) or {}).get("mm") if mkey else None
        month_delay = []
        if isinstance(mraw, str) and mraw.strip():
            for chunk in mraw.split("|"):
                if "=" not in chunk:
                    continue
                mk, mv = chunk.split("=", 1)
                try:
                    mi = int(str(mk).strip()[:2])
                    dv = float(mv)
                except (TypeError, ValueError):
                    continue
                if dv > 0 and mi in MONTHS_AR_FULL:
                    month_delay.append((mi, MONTHS_AR_FULL[mi], dv))
        if month_delay:
            month_delay.sort()
            listing = "، و".join(f"{nm} {num(dv)}" for mi, nm, dv in month_delay)
            p.append(f"والـ Delay فى {w[0]} موزّع على الشهور كده: {listing}.")
            mi, nm, dv = max(month_delay, key=lambda x: x[2])
            nxt = MONTHS_AR_FULL.get(mi % 12 + 1, "")
            p.append(f"وأكتر شهر فيه Delay هو {nm} بـ {num(dv)} بند، ولازم يتقفل قبل ما "
                     f"Lookahead شهر {nxt} يبدأ. لأننا لو دخلنا الشهر الجديد وفيه بنود من {nm} "
                     "لسه مفتوحة، ده هيكون مشكلة كبيرة، ومحتاج Maneuvering Resources "
                     "وإعادة توزيع للموارد، عشان نغطّى الـ Lag ده.")
    p.append("وكل الأرقام دي من صفحة الـ Overview نفسها.")
    return " ".join(p)

def section_text(key, v, prev):
    name = NAMES.get(key, key)
    p = [f"هاي، أنا ليزا. بتكلمك عن صفحة {name} في Progress Engineering، ACC Project Performance Insights Dashboard.",
         "فيها نفس ترتيب الأوفر فيو: بار شهري بيقارن الإجمالي بالمتسلّم، "
         "ودونات بنسبة الإنجاز، ولوحة Lookahead بتقارن الفاضل بالمتأخر شهر بشهر."]
    if v.get("t") and v.get("a"):
        _r = v.get("r")
        if _r is None:
            _r = v["t"] - v["a"]
        p.append(f"إجمالي البنود {v['t']}، اتسلّم منها {v['a']}، وفاضل {num(_r)}.")
    elif v.get("r") is not None:
        p.append(f"فاضل في القسم ده {v['r']} بند.")
    if v.get("n"):
        p.append(f"ومنهم {v['n']} بند من غير Log Status، ودول لازم حالتهم تتثبت الأول.")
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
    ms = months_sentence_mm(v.get("mm", ""))
    if ms:
        p.append(ms)
    ch = change_sentence(key, v, prev)
    if ch:
        p.append(ch)
    return " ".join(p)


def tts(text, out_mp3, tries=3):
    body = {
        "contents": [{"parts": [{"text": STYLE + text}]}],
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
                            "-filter:a", f"atempo={TEMPO}",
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
    prev_path = pathlib.Path("prev.json")
    prev = json.loads(prev_path.read_text(encoding="utf-8")) if prev_path.exists() else {}
    failed = []
    first = True
    for key in ORDER:
        if key not in data:
            continue
        if ONLY and key not in ONLY:
            continue
        if not first:
            time.sleep(25)
        first = False
        vals = data[key]
        if key == "overview":
            text = overview_text(vals, data, prev)
        else:
            text = section_text(key, vals, prev)
        print(f"{key}: {len(text)} chars")
        if not tts(text, OUT / f"{key}.mp3"):
            failed.append(key)
    if failed:
        print("FAILED: " + ", ".join(failed))
        raise SystemExit(1)

main()
