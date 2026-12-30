import base64, json, os, pathlib, subprocess, time, urllib.request, wave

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

def sentence(key, v, data):
    p = []
    if v.get("t") and v.get("a"):
        p.append(f"إجمالي البنود {v['t']}، اتسلّم منها {v['a']}، وفاضل {v['t'] - v['a']} بند")
    elif v.get("r"):
        p.append(f"فاضل {v['r']} بند")
    if v.get("n"):
        p.append(f"في {v['n']} بند لسه من غير Log Status، ودول لازم حالتهم تتثبت الأول")
    if v.get("po"):
        p.append(f"و{v['po']} بند مؤجل")
    if v.get("d"):
        s = f"متوسط التأخير {v['d']} يوم"
        if v.get("mx"):
            s += f"، وأطول تأخير {v['mx']} يوم"
        p.append(s)
    if v.get("p"):
        p.append(f"نسبة الالتزام {v['p']} في المية، وده رقم محتاج وقفة")
    if v.get("s"):
        p.append(f"الإجراء المطلوب {v['s']} جلسات")
    if not p:
        p.append("مفيش أرقام جديدة")
    if key == "overview":
        head = "تقرير حالة الـ Submittals. "
        parts = [f"{NAMES[k]} {vv['r']}" for k, vv in data.items()
                 if k in NAMES and k != "overview" and vv.get("r")]
        if parts:
            p.append("بالقسم: " + "، و".join(parts))
        tail = (" القاعدة: البند المتأخر مع 3 بنود أو أكتر لنفس المسؤول، جلسة واحدة. "
                "والمتأخر بند أو اتنين، تصعيد فردي. والبند اللي من غير حالة، نثبت حالته الأول.")
    else:
        head = f"قسم {NAMES.get(key, key)}. "
        tail = ""
    return head + ". ".join(p) + "." + tail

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
        text = sentence(key, vals, data)
        print(f"{key}: {len(text)} chars")
        if not tts(text, OUT / f"{key}.mp3"):
            failed.append(key)
    if failed:
        print("FAILED: " + ", ".join(failed))
        raise SystemExit(1)

main()
