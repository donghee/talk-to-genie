"""하네스마다 기록에서 답을 제대로 읽는지 본다 (가짜 기록). 표준 라이브러리만 쓴다.
  test_harness.py [tmux 대상]: 그 창에서 도는 하네스에게 진짜로 일을 하나 맡겨 본다"""
import asyncio, json, os, sys, tempfile
from pathlib import Path
sys.dont_write_bytecode = True
import harness
from claude_code import ClaudeCode
from pi import Pi
M = "[Call 01:02:03]"

def claude(home, who, *parts):
    parts = [{"type": "text", "text": p} if p else {"type": "tool_use"} for p in parts]
    return home / ".claude/projects/x/S.jsonl", {"type": who, "message": {"role": who, "content": parts}}
def pi(home, who, *parts):
    parts = [{"type": "text", "text": p} if p else {"type": "toolCall"} for p in parts]
    return home / ".pi/agent/sessions/x/S.jsonl", {"type": "message", "message": {"role": who, "content": parts}}

def records():
    res = {}
    for kind, write in ((ClaudeCode, claude), (Pi, pi)):
        with tempfile.TemporaryDirectory() as d:
            os.environ["HOME"] = d; os.environ.pop("PI_CODING_AGENT_DIR", None); h = kind("x")
            def add(who, *parts):
                f, r = write(Path(d), who, *parts); f.parent.mkdir(parents=True, exist_ok=True)
                with f.open("a") as o: print(json.dumps(r, ensure_ascii=False, separators=(",", ":")), file=o)
            read = lambda: h.answer("S", M)
            add("assistant", "앞 대화의 답"); ok = read() == ""
            add("user", M + " 세어 줘"); ok &= read() == ""
            add("assistant", "볼게요", None); add("toolResult" if kind is Pi else "user", "3"); ok &= read() == ""
            add("assistant", "세 개예요"); res[f"{kind.name}: 도구를 쓴 뒤의 마지막 답만 읽는다"] = ok and read() == "세 개예요"
        if kind is Pi: res["Pi: 화면으로 새 대화를 안다"], res["Pi: 끊긴 일에 다음 일의 답을 주지 않는다"] = asyncio.run(fresh()), aborted()
    return res

async def fresh():
    async def screen(target): return shown
    async def no(self): return False
    import pi as m; old, m.screen, Pi.working = (m.screen, Pi.working), screen, no; seen = []
    for shown in ("/tmp\n0.0%/1.0M (auto)   (deepseek) x", "/tmp\n↑564 ↓276 $0.001 0.0%/1.0M (auto)   (deepseek) x"): seen.append(await Pi("x").fresh())
    m.screen, Pi.working = old; return seen == [True, False]

def aborted():
    line = lambda role, text, **k: json.dumps({"type": "message", "message": {"role": role, "content": [{"type": "text", "text": text}], **k}}, ensure_ascii=False)
    h = Pi("x"); lines = [line("user", M + " 하나"), line("assistant", "", stopReason="aborted"), line("user", "둘"), line("assistant", "둘의 답", stopReason="stop")]
    h.records = lambda sid, mark: h.until_next(lines, mark)
    return h.answer("S", M) == ""

async def real(target):
    h = await harness.find(target)
    if not h: return {"하네스를 찾았다": False}
    a = await h.ask("Run `sleep 4; echo $((6*7))` in the shell, then tell me the number in one short sentence."); print(a)
    return {f"{h.name}: 일을 맡기고 답을 받았다": a.startswith("끝났다") and "42" in a, "쉬고 있다": not await h.working(), "대화를 안다": bool(await h.session()), "두 번째 일에는 안내가 안 붙는다": await h.note() == ""}

res = asyncio.run(real(sys.argv[1])) if len(sys.argv) > 1 else records()
for k, v in res.items(): print("✓" if v else "✗", k)
sys.exit(not all(res.values()))
