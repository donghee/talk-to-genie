# /// script
# requires-python = ">=3.11"
# dependencies = ["google-genai>=1.50", "websockets>=15", "sherpa-onnx>=1.10", "sentencepiece>=0.2", "numpy"]
# ///
"""talk-to-genie live: 앞에서는 라이브 모델이 끊김 없이 대화하고, 일은 tmux 창의 하네스(Claude Code, Pi)에게 맡긴다.

  Live Mic (/live 페이지에서 하는 말) → 라이브 모델 → Live Speaker (/live 페이지에서 들리는 말)
                                           ↕ 도구: ask_claude, ask_quick, read_terminal, press_key, call_phone
                                      tmux 창 (harness.py → claude_code.py, pi.py)
                                           ↕ 라이브 도구(live_tools.py): 바로가기(~/.config/talk-to-genie/shortcuts 의 media, login, show, android …)를 하네스를 거치지 않고 바로 실행한다

누가 마이크를 이었을 때만 라이브 모델에 접속한다. 사용법은 README.md.
"""
import asyncio, json, logging, math, os, re, signal, sys, time
from array import array
from pathlib import Path
from google.genai import types
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import live_model, harness, live_tools
from harness import run
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "parallel-assistant"))
import parallel

E = lambda name, default: os.environ.get("GENIE_LIVE_" + name) or default
TARGET = E("TARGET", "")
MODEL = E("MODEL", live_model.DEFAULT)        # API 의 전체 이름: gemini-4-live, qwen-audio-3.1-live, qwen-audio-3.1-realtime-plus
VOICE = E("VOICE", "Kore")
MIC_SINK = E("MIC_SINK", "live_mic")      # /live 페이지가 마이크 소리를 트는 곳. 여기에 소리를 트는 프로그램이 있으면 누가 이어진 것이다
SPEAKER = E("SPEAKER", "live_speaker")
INTERRUPT = E("INTERRUPT", "") == "1"         # 1 이면 끼어들 때 말을 멈춘다. 기본은 끝까지 말한다: 그동안 사용자가 한 말은 모델이 못 듣는다(2026-12-13 gemini-4-live 로 확인). Qwen 에는 안 통한다
STOP = E("STOP", "1") == "1" and not INTERRUPT and not MODEL.startswith("qwen")      # 말하는 동안 "그만", "멈춰", "잠깐(만)"에만 멈춘다 (stopword.py). 0 이면 끈다
QUICK_STYLE = """실시간 통화 중에 맡긴 일이다. 답을 두 부분으로 쓰고, 사이에 --- 만 있는 줄을 하나 둔다.
앞: 그대로 말로 전할 두세 문장. 목록, 주소, 표는 쓰지 않는다.
뒤: 화면에 보여 줄 자세한 내용. 여러 가지를 찾았으면 번호를 붙여 하나씩 쓰고 날짜와 출처 주소를 붙인다."""      # ask_quick 의 답
PHONE = Path(__file__).resolve().parent.parent / "phone"
RESUME_SEC = 120                              # 끊긴 뒤 이 안에 다시 이어지면 하던 대화를 이어 간다
CALL_GAP, CALLS_PER_HOUR = 60, 5              # 전화를 다시 걸 수 있는 간격(초), 한 시간에 걸 수 있는 횟수
KEYS = ["Enter", "Escape", "Up", "Down", "Left", "Right", "Tab", "Space", *"123456789"]
log = logging.getLogger("live")      # 기록과 터미널에 넣는 글은 사용자가 쓰는 말과 상관없이 영어로 쓴다. 말한 내용과 맡긴 일만 그대로
LABEL = {"나": "Me", "지니": "Genie"}      # 기록에 적는 이름. talk-to-genie live status 가 이 줄을 뺀다

PROMPT = Path(E("PROMPT", "") or Path(__file__).resolve().parent / "prompt.md")      # 라이브 모델에게 주는 말. 새 대화마다 다시 읽는다
OTHER = """
## 지금 터미널에서 일하는 것

지금 터미널에는 Claude 가 아니라 {name} 이(가) 돌고 있다. 위에서 '터미널의 Claude'라고 한 것은 {name} 이고, ask_claude 로 맡기면 {name} 이(가) 한다.
사용자에게도 {name} 이라고 말한다. pickle 과 auto-login 스킬은 {name} 도 파일을 읽어서 쓴다. 에이전트 모드(float, team, background, panel)는 Claude 만 바꿀 수 있다. ask_quick 은 그대로 따로 띄운 새 일꾼이 한다.
"""
TOOLS = [{"function_declarations": [
    {"name": "ask_claude", "behavior": "NON_BLOCKING",
     "description": "tmux 터미널의 Claude 에게 맡긴다. 이 컴퓨터를 만져야 하거나(파일, 코드, 실행, 설정, 메일, 일정, 브라우저) 앞 대화를 알아야 하는 일만. 나머지는 ask_quick. 앞일이 안 끝났으면 기다릴 수 있다. 라이브 도구(media, login, shortcut, show, android)로 되는 일은 그것이 훨씬 빠르다.",
     "parameters": {"type": "OBJECT", "properties": {"task": {"type": "STRING", "description": "맡길 일. 한국어로, 그것만 읽고도 알 수 있게"}}, "required": ["task"]}},
    {"name": "ask_quick", "behavior": "NON_BLOCKING",
     "description": "일을 맡기는 기본 도구. 새 일꾼이 바로 시작하고, 여러 개를 한꺼번에 맡길 수 있다. 검색, 뉴스, 사실 확인, 비교, 설명, 글쓰기, 설계와 조언. 이 컴퓨터를 만지지 못하고 앞 대화를 모른다. 못 하는 일이면 저절로 ask_claude 로 넘어간다.",
     "parameters": {"type": "OBJECT", "properties": {"task": {"type": "STRING", "description": "맡길 일. 한국어로, 앞 대화를 몰라도 그것만 읽고 알 수 있게"}}, "required": ["task"]}},
    {"name": "read_terminal", "behavior": "NON_BLOCKING", "description": "tmux 터미널에 지금 보이는 화면을 읽는다.",
     "parameters": {"type": "OBJECT", "properties": {}}},
    {"name": "press_key", "behavior": "NON_BLOCKING",
     "description": "터미널에 키를 하나 누른다. 화면에 뜬 선택지를 사용자가 골랐을 때, 또는 list_jobs 에 없는 일(사용자가 터미널에 직접 시킨 일)을 멈추라고 할 때(Escape)만 쓴다. 맡긴 일의 취소는 cancel_job. 영상이나 소리를 끄는 데는 쓰지 않는다: 그건 media 로 한다.",
     "parameters": {"type": "OBJECT", "properties": {"key": {"type": "STRING", "enum": KEYS}}, "required": ["key"]}},
    {"name": "list_jobs", "behavior": "NON_BLOCKING",
     "description": "맡긴 일의 목록: 번호, 누가 하는지, 얼마나 됐는지, 무슨 일인지, 방금 끝난 일. 무엇을 하고 있냐, 어떻게 됐냐고 물을 때와 무엇을 취소할지 고를 때.",
     "parameters": {"type": "OBJECT", "properties": {}}},
    {"name": "cancel_job", "behavior": "NON_BLOCKING",
     "description": "맡긴 일을 골라서 취소한다. 나머지는 그대로 한다. 이미 바꾼 것은 되돌리지 않는다. 번호를 모르면 list_jobs 를 먼저 부른다.",
     "parameters": {"type": "OBJECT", "properties": {"numbers": {"type": "STRING", "description": "list_jobs 의 번호. 여럿이면 쉼표로(예: 1,3). 모두면 all"}}, "required": ["numbers"]}},
    {"name": "call_phone", "behavior": "NON_BLOCKING",
     "description": "등록된 번호로 전화를 건다. 통화료가 나온다. 받은 사람이 이 대화에 들어오는지(라이브), 터미널의 Claude 와 따로 통화하는지(워키토키)는 전화 설정에 달렸고, 받으면 결과에 알려 준다. last4 가 없으면 걸 수 있는 번호의 목록을 준다.",
     "parameters": {"type": "OBJECT", "properties": {"last4": {"type": "STRING", "description": "번호의 끝 네 자리"},
                    "confirmed": {"type": "BOOLEAN", "description": "그 번호로 걸겠냐고 물었고 사용자가 그러라고 대답했을 때만 true"}}}},
]}]


# ── 전화 걸기 (talk-to-genie phone) ──────────────────────────
async def dial(number):
    """call.py 로 건다. 등록 여부, 통화 중, 전화 서비스가 켜졌는지는 거기서도 본다."""
    p = await asyncio.create_subprocess_exec(sys.executable, "call.py", number, cwd=PHONE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    out, _ = await p.communicate()
    return p.returncode == 0, out.decode(errors="replace").strip().splitlines()[-1:] or [""]

class Phone:
    """라이브 모델이 잘못 알아듣거나 속아도 전화가 함부로 걸리지 않게, 지킬 것을 여기 코드로 막는다:
    등록된 번호만, 묻고 나서 사용자가 말한 뒤에만, 간격과 횟수를 두고. 전체 번호는 라이브 모델에게 주지 않는다."""
    def __init__(self): self.asked, self.made, self.busy = {}, [], False      # {끝 네 자리: 물은 때}, 건 때들

    def numbers(self):
        sys.path.insert(0, str(PHONE))
        try: import auth; return auth.owners()
        except ImportError: return []
        finally: sys.path.remove(str(PHONE))

    def joins(self):
        """전화가 이 대화로 들어오는가 (전화 설정이 라이브인가)"""
        sys.path.insert(0, str(PHONE))
        try: import auth; return auth.call_mode() == "live"
        except ImportError: return False
        finally: sys.path.remove(str(PHONE))

    async def call(self, last4, confirmed, user_spoke):
        """user_spoke: 사용자의 말이 마지막으로 들어온 때"""
        own, last4, now = self.numbers(), re.sub(r"\D", "", str(last4 or ""))[-4:], time.monotonic()
        if not own: return "등록된 번호가 없다. 컴퓨터에서 talk-to-genie phone setup 을 해야 한다"
        listing = "걸 수 있는 번호의 끝 네 자리: " + ", ".join(sorted({o[-4:] for o in own}))
        if len(last4) < 4: return listing + ". 어디로 걸지 사용자에게 물어라"
        hit = [o for o in own if o.endswith(last4)]
        if not hit: return "등록되지 않은 번호라 걸 수 없다. " + listing
        if len(hit) > 1: return "끝자리가 같은 번호가 여럿이라 여기서는 걸 수 없다"
        self.made = [t for t in self.made if now - t < 3600]
        if self.busy: return "지금 걸고 있다"
        if self.made and now - self.made[-1] < CALL_GAP: return "방금 걸었다. %d초 뒤에 다시 걸 수 있다" % (CALL_GAP - (now - self.made[-1]))
        if len(self.made) >= CALLS_PER_HOUR: return "한 시간에 %d번까지만 걸 수 있다. 나중에 다시 해야 한다" % CALLS_PER_HOUR
        asked = self.asked.get(last4, -1e9)
        if not confirmed or now - asked > 120 or user_spoke <= asked:
            self.asked = {last4: now}
            return f"아직 걸지 않았다. 끝자리 {last4}번으로 걸지, 통화료가 나온다고 사용자에게 묻고 대답을 들어라"
        self.asked, self.busy = {}, True; self.made.append(now)
        log.info("calling the number ending in %s", last4)
        try: ok, (line,) = await dial(hit[0])
        finally: self.busy = False
        log.info("call result: %s", "answered" if ok else "not connected")
        return (("받았다. 이제 그 사람도 이 대화를 듣고 말한다" if self.joins() else "받았다. 그 전화는 터미널의 Claude 와 이어졌다(워키토키). 알림음 뒤에 말하면 된다. 너는 그 통화를 듣지 못한다") if ok else "걸리지 않았다: ") + ("" if ok else re.sub(r"\d{7,}", "(번호)", line))


# ── 소리 ────────────────────────────────────────────────
NO_MOVE = ["--property=node.dont-reconnect=true", "--property=node.dont-fallback=true", "--client-name=genie-live"]

class Player:
    """라이브 모델의 말(24kHz)을 실제 속도로 튼다. 끼어들면 아직 안 튼 것을 버린다."""
    STEP = 24000 * 2 // 50      # 20ms
    def __init__(self): self.buf, self.mute = bytearray(), False      # mute: 멈춘 답의 나머지를 버리는 중
    def add(self, pcm):
        if not self.mute: self.buf += pcm
    def clear(self): self.buf.clear()
    async def run(self):
        p = await asyncio.create_subprocess_exec("pacat", "--playback", "-d", SPEAKER, "--format=s16le", "--rate=24000", "--channels=1", "--raw",
                                                 "--latency-msec=60", *NO_MOVE, stdin=asyncio.subprocess.PIPE)
        try:
            while True:         # 조용할 때도 빈 소리를 보낸다: pacat 의 작은 버퍼가 차면 drain 이 실제 속도로 막아 준다
                chunk = bytes(self.buf[:self.STEP]); del self.buf[:self.STEP]
                p.stdin.write(chunk.ljust(self.STEP, b"\0")); await p.stdin.drain()
                await asyncio.sleep(0.018)
        finally:
            if p.returncode is None: p.kill()

async def someone():
    """/live 페이지가 마이크를 이었는가. /term, / 와 워키토키 전화는 다른 장치(Walkie Mic)를 쓰므로 여기 안 잡힌다."""
    sinks = dict(l.split("\t")[1::-1] for l in (await run("pactl", "list", "short", "sinks")).splitlines() if "\t" in l)
    return any(l.split("\t")[1] == sinks.get(MIC_SINK) for l in (await run("pactl", "list", "short", "sink-inputs")).splitlines() if "\t" in l)


# ── 대화 ────────────────────────────────────────────────
async def calls():
    """지금 마이크를 이은 전화들의 번호(sink-input). talk-to-genie phone 이 붙인 이름으로 안다. 못 읽으면 None."""
    sinks = dict(l.split("\t")[:2] for l in (await run("pactl", "list", "short", "sinks")).splitlines() if "\t" in l)
    try: return {i["index"] for i in json.loads(await run("pactl", "-f", "json", "list", "sink-inputs"))
                 if sinks.get(str(i["sink"])) == MIC_SINK and i["properties"].get("application.name") == "genie-phone"}
    except (ValueError, KeyError, TypeError): return None

class Job:
    """맡긴 일 하나. mark: 터미널에 입력했으면 그 표시. end: 끝난 때"""
    def __init__(self, n, kind, text): self.n, self.kind, self.text, self.start, self.mark, self.task, self.end, self.how = n, kind, " ".join(text.split()), time.monotonic(), None, None, None, ""

class Live:
    def __init__(self):
        self.work = []                        # 맡긴 일들(Job). 끝난 것은 다섯 개까지 남긴다
        self.client = live_model.client(Path(__file__).resolve().parent, MODEL)
        self.agent, self.quick, self.player, self.phone = harness.kinds()[0](TARGET), parallel.Parallel(QUICK_STYLE, pane=TARGET), Player(), Phone()
        self.ended, self.calls = 0.0, set()
        self.session, self.ready, self.handle, self.jobs, self.said = None, asyncio.Event(), None, set(), {"나": "", "지니": ""}
        self.prompt = PROMPT.read_text()      # 파일이 없으면 켤 때 바로 안다
        self.stop, self.heard, self.talking, self.stops = None, asyncio.Queue(50), 0.0, []      # 멈추는 말을 듣는 것, 거기 줄 소리, 지니가 마지막으로 말한 때, 하네스에게 아직 안 알린 멈춤
        self.tell, self.words, self.loud, self.wrote = asyncio.Lock(), 0, 0.0, 0.0      # 지니가 말한 글자 수, 사용자 소리·말이 마지막으로 있던 때

    def config(self):
        return types.LiveConnectConfig(
            response_modalities=["AUDIO"], system_instruction=self.prompt, tools=[{"function_declarations": TOOLS[0]["function_declarations"] + live_tools.declarations()}],      # 바로가기 목록은 접속할 때마다 새로
            speech_config={"voice_config": {"prebuilt_voice_config": {"voice_name": VOICE}}, "language_code": "ko-KR"},
            input_audio_transcription={}, output_audio_transcription={},
            realtime_input_config={"activity_handling": "START_OF_ACTIVITY_INTERRUPTS" if INTERRUPT else "NO_INTERRUPTION"},
            context_window_compression={"sliding_window": {}}, session_resumption={"handle": self.handle})

    async def pick(self):
        """창에서 도는 것이 바뀌었으면(Claude 를 끝내고 Pi 를 켰으면) 그것으로 바꾼다."""
        if not await self.agent.running() and (h := await harness.find(TARGET)): self.agent = h; log.info("harness: %s", h.name)

    def flush(self, *who):
        for w in who or self.said:
            if t := self.said[w].strip(): log.info("%s: %s", LABEL[w], t)
            self.said[w] = ""

    def listing(self):
        now, who = time.monotonic(), {"ask_quick": "빠른 일꾼", "ask_claude": f"터미널의 {self.agent.name}"}; on = [j for j in self.work if not j.end]
        return "\n".join(["하고 있는 일: " + ("" if on else "없다"), *[f"{j.n}번: {j.text[:120]} ({who[j.kind]}, 맡긴 지 {now - j.start:.0f}초)" for j in on],
                          *(["끝난 일:"] * (len(on) < len(self.work))), *[f"{j.n}번: {j.text[:60]} ({j.how}, {now - j.end:.0f}초 전)" for j in self.work if j.end]])

    async def cancel(self, numbers):
        """고른 일만 취소한다."""
        on = [j for j in self.work if not j.end]; every = str(numbers).strip().lower() == "all"; want = {int(x) for x in re.findall(r"\d+", str(numbers))}
        hit = [j for j in on if every or j.n in want]
        if not hit: return "그 번호로 하고 있는 일이 없다. 취소한 것이 없다.\n" + self.listing()
        def drop(js):
            for j in js: j.how = "취소"; j.task.cancel()      # 이 뒤에 온 답은 전하지 않는다
        typed = [j for j in hit if j.mark]; drop([j for j in hit if not j.mark])      # 아직 터미널에 안 넣었거나 빠른 일꾼이 하는 일은 바로
        ok, how = await self.agent.cancel([j.mark for j in typed]) if typed else (True, "바로 멈췄다")
        if ok: drop(typed)
        else: hit = [j for j in hit if j not in typed]
        if not hit: return f"취소하지 못했다: {how}.\n" + self.listing()
        await asyncio.wait([j.task for j in hit], timeout=5)
        log.info("cancelled %s: %s", ", ".join(str(j.n) for j in hit), how)
        return f"취소한 일: {', '.join(f'{j.n}번 {j.text[:60]}' for j in hit)}. {how}. 이미 바꾼 것이 있으면 그대로 남아 있다.\n" + self.listing()

    async def tool(self, fc, session):
        """도구 하나. 맡기는 일이면 목록에 올리고, 취소되면 조용히 끝낸다."""
        if fc.name not in ("ask_claude", "ask_quick"): return await self._tool(fc, session)
        j = Job(max([x.n for x in self.work], default=0) + 1, fc.name, (fc.args or {}).get("task", "")); j.task = asyncio.current_task(); self.work.append(j)
        try: await self._tool(fc, session, j)
        except asyncio.CancelledError:
            if j.how != "취소": raise
            j.task.uncancel()
            if self.ready.is_set() and self.session is session:
                await session.send_tool_response(function_responses=[types.FunctionResponse(id=fc.id, name=fc.name, response={"result": "사용자가 취소했다"}, scheduling="SILENT")])
        finally:
            j.end, j.how = j.end or time.monotonic(), j.how or "끝남"
            for old in [x for x in self.work if x.end][:-5]: self.work.remove(old)

    async def _tool(self, fc, session, j=None):
        args = fc.args or {}
        try:
            await self.pick()
            if fc.name == "ask_claude": result = await self.agent.ask(self.with_stops(args.get("task", "")), j)
            elif fc.name == "list_jobs": result = self.listing()
            elif fc.name == "cancel_job": result = await self.cancel(args.get("numbers", ""))
            elif fc.name == "ask_quick":
                self.quick.cwd = (await run("tmux", "display-message", "-p", "-t", TARGET, "#{pane_current_path}")).strip() or None      # Claude 가 이미 도는 폴더라 신뢰를 다시 묻지 않는다
                a = await self.quick.ask(args.get("task", ""))
                if a.kind == "ANSWER":
                    self.job(self.agent.show(args.get("task", ""), a.detail, parallel.OUT))
                    result = f"끝났다. 자세한 내용은 터미널의 {self.agent.name} 창에도 나온다. 답:\n" + a.spoken
                else: j.kind = "ask_claude"; result = await self.agent.ask(self.with_stops(args.get("task", "")), j)      # 못 하는 일은 터미널의 하네스에게
            elif fc.name == "read_terminal": result = (await harness.screen(TARGET))[-4000:]
            elif fc.name == "press_key" and args.get("key") in KEYS:
                log.info("key pressed: %s", args["key"])
                await run("tmux", "send-keys", "-t", TARGET, args["key"]); await asyncio.sleep(1); result = "눌렀다. 지금 화면:\n" + (await harness.screen(TARGET))[-2500:]
            elif fc.name == "call_phone": result = await self.phone.call(args.get("last4"), args.get("confirmed") is True, self.wrote)
            elif fc.name in live_tools.names(): result = await live_tools.call(fc.name, args, TARGET)
            else: result = "없는 도구나 키다"
        except Exception as e:
            log.error("tool failed %s: %s", fc.name, type(e).__name__); result = "실패했다"
        if j: j.end, j.how = time.monotonic(), j.how or "끝남"      # 답이 왔다. 전하기를 기다리는 동안은 취소할 일이 아니다
        if result is None:                # 앞 결과와 함께 이미 전했다
            # scheduling 은 response 안이 아니라 FunctionResponse 의 칸에 넣는다: 안에 넣으면 무시되어, 묶인 일의 수만큼 같은 말을 되풀이한다 (2026-12-14 gemini-4-live 로 확인)
            if self.ready.is_set() and self.session is session:
                await session.send_tool_response(function_responses=[types.FunctionResponse(
                    id=fc.id, name=fc.name, response={"result": "앞서 전한 답에 함께 들어 있다"}, scheduling="SILENT")])
            return
        async with self.tell:             # 결과가 여럿이면 하나씩 전한다
            for n in range(3):
                await self.ready.wait()   # 그사이 끊겼으면 다시 이어졌을 때 전한다
                await self.quiet()
                if not self.ready.is_set(): continue
                before = self.words
                if n == 0 and self.session is session:
                    await session.send_tool_response(function_responses=[types.FunctionResponse(
                        id=fc.id, name=fc.name, response={"result": result}, scheduling="WHEN_IDLE")])
                    if "flash" in MODEL: continue      # 플래시는 도구의 결과만으로는 말을 꺼내지 않는다. 바로 글로도 전한다
                else:
                    await self.session.send_realtime_input(text=f"(앞서 맡긴 {fc.name} 의 결과다. 아직 안 전했으면 사용자에게 전해라)\n{result}")
                for _ in range(80):       # 말하기 시작하는지 본다. 끼어들면 결과가 묻히므로 다시 전한다
                    await asyncio.sleep(0.1)
                    if self.words > before + 5: return
            log.warning("the result was probably not spoken: %s", fc.name)

    async def quiet(self):
        """둘 다 말하지 않을 때까지 (최대 20초). 사용자가 말하는 도중에 결과를 보내면 라이브 모델이 잊어버린다."""
        for _ in range(200):
            if not self.player.buf and time.monotonic() - max(self.loud, self.wrote) > 1.5: return
            await asyncio.sleep(0.1)

    def job(self, coro):
        t = asyncio.create_task(coro); self.jobs.add(t); t.add_done_callback(self.done)
    def done(self, t):
        self.jobs.discard(t)
        if not t.cancelled() and t.exception(): log.error("could not pass on the result: %s", type(t.exception()).__name__)

    async def load_stop(self):
        try:
            import stopword
            self.stop = await asyncio.to_thread(stopword.StopWord); log.info("stop words ready")
        except Exception as e: log.warning("no stop words: %s %s", type(e).__name__, str(e)[:150])      # 없어도 대화는 된다

    async def show_stop(self, word):
        """멈춘 것을 터미널에도 보인다: 그 창을 보고 있는 tmux 화면의 알림 줄에 4초. 창에는 입력하지 않는다(하던 일이 끊긴다)."""
        self.stops.append(f'{time.strftime("%H:%M:%S")} "{word}"'); del self.stops[:-5]
        for l in (await run("tmux", "list-clients", "-F", "#{client_name} #{pane_id}")).splitlines():
            client, _, pane = l.rpartition(" ")
            if pane == TARGET: await run("tmux", "display-message", "-c", client, "-d", "4000", "-l", f'Genie stopped: "{word}"')

    def with_stops(self, task):
        """지난 일 뒤에 멈춘 것을 다음 일에 붙여 하네스의 대화 기록에도 남긴다."""
        if not task.strip() or not self.stops: return task
        note = ", ".join(self.stops); self.stops.clear()
        return f"{task} (For the record, nothing to do: the user stopped Genie at {note}.)"

    async def watch(self, session):
        """지니가 말하는 동안 멈추라는 말이 들리면 그 답을 끊는다. 다른 말에는 아무것도 하지 않는다."""
        db = lambda v: f"{20 * math.log10(max(v, 1) / 32768):.0f} dB"      # 마이크 소리의 크기. 말소리는 보통 -35 dB 보다 크다
        began, peak, top, n, first = None, 0, 0, 0, None      # 지니가 말하기 시작한 때, 이번 말의 크기, 그동안 가장 큰 소리, 들은 말의 수, 이번 말의 글이 처음 나온 때
        while True:
            pcm = await self.heard.get(); now = time.monotonic()
            if pcm is None:      # 지니의 말이 끝났다
                got = self.stop.reset()
                if began: log.info("stop words: Genie spoke %.0f s, mic peak %s, heard %d%s", now - began, db(top), n, f", last one too late: {got}" if got else "")
                began, peak, top, n, first = None, 0, 0, 0, None; continue
            if not began: began = now; log.info("stop words: listening while Genie speaks")
            loud = max(map(abs, array("h", pcm))); peak, top = max(peak, loud), max(top, loud)
            got = await asyncio.to_thread(self.stop.feed, pcm)
            if self.stop.text and first is None: first = now
            if got is False: continue
            took, level = now - (first or now), db(peak); peak, first, n = 0, None, n + 1
            if got is not True: log.info('stop words: heard "%s", not a stop word, mic %s', got, level); continue
            log.info('stop words: heard "%s", STOP %.1f s after the first sound, mic %s, dropped %.1f s of speech', self.stop.word, took, level, len(self.player.buf) / 48000)
            self.player.mute = True; self.player.clear(); self.job(self.show_stop(self.stop.word))
            # 소리만 버리면 모델은 뒤에서 계속 말하느라 다음 말을 못 듣는다. 이 글이 하던 답을 바로 끝낸다
            await session.send_client_content(turns={"role": "user", "parts": [{"text": "(사용자가 그만하라고 했다. '네.'라고만 말하고 다음 말을 기다려라)"}]}, turn_complete=True)

    def hear_stop(self, pcm):
        """지니가 말하는 동안의 마이크 소리만 watch 에 준다."""
        if not self.stop: return
        now = time.monotonic()
        if self.player.buf: self.talking = now
        if now - self.talking < 1: item = pcm
        elif self.stop.fresh: return
        else: item = None
        if self.heard.full(): self.heard.get_nowait(); log.warning("stop words: too slow, dropped 40 ms")      # 밀리면 오래된 것부터 버린다
        self.heard.put_nowait(item)

    async def listen(self, session):
        p = await asyncio.create_subprocess_exec("parec", "-d", MIC_SINK + ".monitor", "--format=s16le", "--rate=16000", "--channels=1", "--raw",
                                                 "--latency-msec=20", *NO_MOVE, stdout=asyncio.subprocess.PIPE)
        try:
            while True:
                pcm = await p.stdout.readexactly(1280)      # 40ms
                if max(map(abs, array("h", pcm))) > 1500: self.loud = time.monotonic()
                self.hear_stop(pcm)
                await session.send_realtime_input(audio=types.Blob(data=pcm, mime_type="audio/pcm;rate=16000"))
        finally:
            if p.returncode is None: p.kill()

    async def hear(self, session):
        while True:
            async for m in session.receive():
                if m.session_resumption_update and m.session_resumption_update.resumable: self.handle = m.session_resumption_update.new_handle
                if m.go_away: log.info("session time is running out: reconnecting"); return
                if m.tool_call:
                    for fc in m.tool_call.function_calls: self.job(self.tool(fc, session))
                if not (c := m.server_content): continue
                if c.interrupted: self.player.clear(); self.player.mute = False; self.flush()
                if c.input_transcription and c.input_transcription.text:
                    self.wrote = time.monotonic()
                    if c.input_transcription.text.strip(): self.flush("지니")      # Qwen 은 빈 글로 온다
                    self.said["나"] += c.input_transcription.text
                if c.output_transcription and c.output_transcription.text: self.flush("나"); self.said["지니"] += c.output_transcription.text; self.words += len(c.output_transcription.text)
                for part in (c.model_turn.parts or []) if c.model_turn else []:
                    if part.inline_data: self.player.add(part.inline_data.data)
                if c.turn_complete: self.player.mute = False; self.flush()

    async def gone(self):
        miss = 0
        while miss < 3:
            if (now := await calls()) is not None:
                if now - self.calls: self.agent.briefed = ""; log.info("phone connected")      # 새 전화면 터미널의 하네스에게 다시 한 번 알려 준다
                self.calls = now
            await asyncio.sleep(1); miss = 0 if await someone() else miss + 1

    async def talk(self):
        """누가 이어져 있는 동안의 대화 하나. 접속은 10분쯤마다 끊기므로 이어서 다시 접속한다."""
        back = self.handle is not None and time.monotonic() - self.ended < RESUME_SEC
        await self.pick()
        if not back: self.handle, self.agent.briefed = None, ""
        fails, hello, self.prompt = 0, True, PROMPT.read_text()
        if self.agent.name != "Claude": self.prompt += OTHER.replace("{name}", self.agent.name)
        gone, play = asyncio.create_task(self.gone()), asyncio.create_task(self.player.run())
        try:
            while not gone.done():
                try:
                    async with self.client.aio.live.connect(model=MODEL, config=self.config()) as s:
                        self.session = s; self.ready.set(); log.info("session open (%s, %s)", "resumed" if self.handle else "new conversation", MODEL)
                        if hello or not self.handle:
                            await s.send_realtime_input(text="(끊겼다가 다시 연결됐다. 다시 연결됐다고만 짧게 말해라)" if back and self.handle else "(방금 연결됐다. '안녕하세요, 지니예요.'라고만 말하고 기다려라)")
                        hello = False
                        tasks = [asyncio.create_task(self.listen(s)), asyncio.create_task(self.hear(s)), asyncio.create_task(self.watch(s))]; self.player.mute = False
                        try: done, _ = await asyncio.wait([*tasks, gone], return_when=asyncio.FIRST_COMPLETED)
                        finally:
                            self.ready.clear()
                            for t in tasks: t.cancel()
                            await asyncio.gather(*tasks, return_exceptions=True)
                        for t in done - {gone}:
                            if t.exception(): raise t.exception()
                        fails = 0
                except Exception as e:
                    self.ready.clear(); fails += 1
                    log.warning("session lost: %s %s", type(e).__name__, str(e)[:200])
                    if fails >= 2: self.handle = None       # 이어 하기가 안 되면 새 대화로
                    await asyncio.wait([gone], timeout=min(30, 2 ** fails))
        finally:
            self.ready.clear(); self.flush(); self.player.clear(); self.ended = time.monotonic()
            for t in (gone, play): t.cancel()
            await asyncio.gather(gone, play, return_exceptions=True)

    async def main(self):
        if STOP: load = asyncio.create_task(self.load_stop())      # 처음에는 받느라 오래 걸리므로 기다리지 않는다
        log.info("waiting: tmux %s, %s", TARGET, MODEL)
        while True:
            if await someone():
                log.info("connected"); await self.talk(); log.info("disconnected")
            await asyncio.sleep(1)


async def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%m-%d %H:%M:%S", stream=sys.stdout)
    for n in ("google_genai", "httpx", "websockets"): logging.getLogger(n).setLevel(logging.ERROR)
    t = asyncio.create_task(Live().main())
    for s in (signal.SIGTERM, signal.SIGINT): asyncio.get_running_loop().add_signal_handler(s, t.cancel)
    try: await t
    except asyncio.CancelledError: log.info("off")

if __name__ == "__main__":
    if not TARGET or (no := live_model.missing(Path(__file__).resolve().parent, MODEL)): sys.exit("missing: " + (" ".join(no) if TARGET else "GENIE_LIVE_TARGET"))
    asyncio.run(main())
