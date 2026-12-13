# /// script
# requires-python = ">=3.11"
# dependencies = ["google-genai>=1.50"]
# ///
"""안내(NOTE)를 대화마다 첫 일에 한 번만 붙이는지, 창의 하네스가 바뀌면 따라가는지 본다. 터미널에 입력하지 않고, 라이브 모델에도 접속하지 않는다 (가짜로 바꾼다)."""
import asyncio, os, sys, time
os.environ.setdefault("GENIE_LIVE_TARGET", "x"); sys.dont_write_bytecode = True
import harness, live
typed, briefs, sid, on, pane = [], [], "a", set(), "claude"      # on: 이어져 있는 전화, pane: 창에서 도는 프로그램
async def run(*c): typed.append(c[-1]) if "-l" in c else None; return ""
async def what(target, w): return pane
async def calls(): return on
async def no(*a): return False
async def session(self): return sid
harness.run, harness.pane, live.someone, live.calls = run, what, no, calls
for k in harness.kinds(): k.working, k.session, k.answer = no, session, lambda self, s, mark: mark

async def main():
    global sid, on, pane
    L, res = live.Live(), {}; L.client = None      # 접속하지 않는다
    async def job():
        await L.pick(); await L.agent.ask("일"); t = typed[-1].partition(" 일")[2]; briefs.append(t == f" ({L.agent.BRIEF})"); return "" if briefs[-1] else t      # 짧은 말(BRIEF)만 붙었으면 빈 글
    async def call(): await asyncio.wait_for(L.talk(), 20)      # 이어졌다가 바로 끊긴다 (someone 이 늘 아니라고 한다)
    n = await job(); res["첫 일에 붙는다"] = n.startswith(" (Live call:") and "pickle and auto-login" in n and "Agents:" not in n and "\n" not in n
    res["다음 일에는 안 붙는다"] = not await job() and not await job()
    res["다음 일마다 짧은 말이 붙는다"] = briefs == [False, True, True] and typed[-1].endswith(" (Live call: short spoken answer in the same language. Show evidence of changes here in the terminal (Claude Code or Pi).)")
    sid = "b"; res["창의 하네스가 새 대화면 다시 한 번"] = bool(await job()) and not await job()
    L.handle, L.ended = "h", time.monotonic(); await call(); res["금방 다시 이어지면 안 붙는다"] = not await job()
    L.handle, L.ended = "h", time.monotonic() - live.RESUME_SEC - 1; await call(); res["새 통화면 다시 한 번"] = bool(await job()) and not await job()
    on = {7}; L.handle, L.ended = "h", time.monotonic(); await call(); res["전화가 새로 이어지면 금방이어도 다시 한 번"] = bool(await job()) and not await job()
    await L.gone(); res["같은 전화가 이어지는 동안은 안 붙는다"] = not await job()
    on = {8}; await L.gone(); res["브라우저로 말하는 중에 온 전화에도 다시 한 번"] = bool(await job()) and not await job()
    pane = "pi"; p = await job(); res["Pi 로 바뀌면 따라가고, Pi 의 안내를 붙인다"] = L.agent.name == "Pi" and "Live call:" in p and "auto-login/SKILL.md" in p and not await job() and "Live call: short" in typed[-1]
    async def fresh(self): return True
    k, harness.kinds()[1].fresh = harness.kinds()[1].fresh, fresh; res["Pi 가 /new 로 새 대화를 시작했으면 다시 한 번"] = bool(await job()); harness.kinds()[1].fresh = k
    await call(); res["라이브 모델에게도 Pi 라고 알려 준다"] = "Pi 이(가) 돌고 있다" in L.prompt
    pane = "zsh"; await L.pick(); res["하네스가 없으면 입력하지 않는다"] = "돌고 있지 않다" in await L.agent.ask("없을 때") and "없을 때" not in typed[-1]
    for k, v in res.items(): print("✓" if v else "✗", k)
    print(n); sys.exit(not all(res.values()))

asyncio.run(main())
