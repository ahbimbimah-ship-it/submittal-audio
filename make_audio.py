import asyncio, json, pathlib
import edge_tts

VOICE = "ar-EG-SalmaNeural"
RATE = "+10%"
OUT = pathlib.Path("docs")

def sentence(v):
    parts = []
    if v.get("r"):  parts.append(f"فاضل {v['r']} بند")
    if v.get("n"):  parts.append(f"{v['n']} بند من غير حالة")
    if v.get("p"):  parts.append(f"الالتزام {v['p']} في المية")
    if v.get("d"):  parts.append(f"متوسط التأخير {v['d']} يوم")
    if v.get("po"): parts.append(f"{v['po']} بند مؤجل")
    if v.get("s"):  parts.append(f"الإجراء: {v['s']} جلسات")
    if not parts:
        return "مفيش أرقام."
    return ". ".join(parts) + "."

async def main():
    OUT.mkdir(exist_ok=True)
    data = json.loads(pathlib.Path("numbers.json").read_text(encoding="utf-8"))
    for key, vals in data.items():
        text = sentence(vals)
        print(f"{key}: {text}")
        c = edge_tts.Communicate(text, VOICE, rate=RATE)
        await c.save(str(OUT / f"{key}.mp3"))

asyncio.run(main())
