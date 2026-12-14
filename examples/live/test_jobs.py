# /// script
# requires-python = ">=3.11"
# dependencies = ["google-genai>=1.50"]
# ///
"""맡긴 일의 목록과 골라서 취소하기. 터미널에 입력하지 않고, 라이브 모델에도 접속하지 않는다 (가짜로 바꾼다).  uv run --script test_jobs.py"""
import asyncio, os, sys, types as T
os.environ.setdefault("GENIE_LIVE_TARGET", "x"); sys.dont_write_bytecode = True
import harness, live
keys, sent, busy, answers = [], [], False, {}      # 터미널에 넣은 것, 라이브 모델에 보낸 답, 하네스가 일하는 중인가, {일: 답}
async def run(*c):
    global busy
    if c[1:2] == ("send-keys",): keys.append(c[-1]); busy = False if c[-1] == "Escape" else True if "-l" in c else busy
    return ""
async def what(t, w): return "claude"
async def working(self): return busy
async def session(self): return "s"
harness.run = live.run = run; harness.pane = what; live.Live.quiet = lambda self: asyncio.sleep(0)
K = harness.kinds()[0]; K.working, K.session = working, session
K.answer = lambda self, s, mark: next((a for t, a in answers.items() if any(k.startswith(f"{mark} {t}") for k in keys)), "")
class Session:
    async def send_tool_response(self, function_responses): r = function_responses[0]; sent.append((r.name, r.response["result"], r.scheduling)); L.words += 99
    async def send_realtime_input(self, text): sent.append(("text", text, "")); L.words += 99
class Quick:
    cwd = None
    async def ask(self, task):
        try: await asyncio.sleep(60)
        except asyncio.CancelledError: keys.append("quick stopped"); raise

async def main():
    global L, busy
    L, S, res = live.Live(), Session(), {}; L.quick = Quick(); L.session = S; L.ready.set()
    def call(name, **a): L.job(L.tool(T.SimpleNamespace(name=name, args=a, id="1"), S))
    async def now(name, **a): n = len(sent); call(name, **a); [await asyncio.sleep(.1) for _ in range(80) if len(sent) == n or sent[-1][0] != name]; return sent[-1][1]
    res["일이 없으면 없다고 한다"] = "없다" in await now("list_jobs")
    call("ask_claude", task="메일 정리"); await asyncio.sleep(2)
    t = await now("list_jobs"); res["맡긴 일이 목록에 나온다"] = "1번: 메일 정리 (터미널의 Claude" in t
    t = await now("cancel_job", numbers="7"); res["없는 번호면 아무것도 취소하지 않는다"] = "취소한 것이 없다" in t and "Escape" not in keys
    t = await now("cancel_job", numbers="1"); res["하나뿐이면 Escape 로 바로 멈춘다"] = keys[-1] == "Escape" and "바로 멈췄다" in t and "하고 있는 일: 없다" in t and "취소" in L.work[0].how and not L.agent.active
    res["취소한 일의 답은 조용히 닫는다"] = ("ask_claude", "사용자가 취소했다", "SILENT") in sent
    keys.clear(); call("ask_claude", task="하나"); await asyncio.sleep(2); call("ask_claude", task="둘"); call("ask_quick", task="셋"); await asyncio.sleep(2.5)
    m = [j.mark for j in L.work if not j.end and j.mark]
    t = await now("cancel_job", numbers="3"); said = next((k for k in keys if "cancelled" in k), "")
    res["섞여 있으면 멈추지 않고 그것만 그만두라고 전한다"] = "Escape" not in keys and m[1] in said and m[0] not in said and "하나" in t.split("하고 있는 일")[1]
    t = await now("cancel_job", numbers="4"); res["빠른 일꾼의 일은 바로 멈춘다"] = "quick stopped" in keys and "Escape" not in keys
    answers["하나"] = "하나의 답"; busy = False; await asyncio.sleep(2); res["남은 일의 답은 그대로 전한다"] = any(n == "ask_claude" and "하나의 답" in r for n, r, _ in sent)
    n = len(sent); keys.clear(); answers.clear(); busy = True
    for t in ("가", "나", "다"): call("ask_claude", task=t)
    await asyncio.sleep(4); answers.update(dict.fromkeys("가나다", "한꺼번에 한 답")); busy = False; await asyncio.sleep(2); got = [s for *_, s in sent[n:]]
    res["한 답으로 함께 끝난 일은 한 번만 말하게 한다"] = sorted(got) == ["SILENT", "SILENT", "WHEN_IDLE"]
    busy = True; keys.clear(); answers.clear(); call("ask_claude", task="넷"); await asyncio.sleep(2); await now("cancel_job", numbers="all")
    res["사용자가 직접 시킨 일이 돌고 있으면 Escape 를 누르지 않는다"] = "Escape" not in keys and any("cancelled" in k for k in keys)
    async def menu(t): return " Do you want to proceed?\n ❯ 1. Yes\n   2. No"
    old, harness.screen = harness.screen, menu; L.agent.active.clear(); busy = True; keys.clear(); call("ask_claude", task="여섯"); await asyncio.sleep(2); t = await now("cancel_job", numbers="all")
    res["고르는 창이 떠 있으면 글을 넣지 않고 못 했다고 한다"] = "취소하지 못했다" in t and "여섯" in t and not any("cancelled" in k for k in keys); harness.screen = old
    for i in range(8): L.work.append(j := live.Job(90 + i, "ask_quick", "x")); j.end = 1
    call("ask_claude", task="다섯"); await asyncio.sleep(.2); [j.task.cancel() for j in L.work if j.task and not j.end]; await asyncio.sleep(.2)
    res["끝난 일은 다섯 개까지만 남긴다"] = len(L.work) <= 5
    for k, v in res.items(): print("✓" if v else "✗", k)
    sys.exit(not all(res.values()))
asyncio.run(main())
