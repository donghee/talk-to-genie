"""모델 없이 하는 시험: 답을 해석하는 것과, 넘기고 다시 하는 순서.  python3 test_parallel.py"""
import asyncio, io, json, os, shutil, subprocess, sys, tempfile
from pathlib import Path
sys.dont_write_bytecode = True
import parallel as P
from parallel import Answer, parse, speakable
ok = lambda name, x: (print("✓" if x else "✗", name), bad.append(name) if not x else None)
bad = []
ok("약속한 모양", parse("ANSWER\n짧은 답이다.\n---\n1. 자세한 글") == Answer("ANSWER", "짧은 답이다.", "1. 자세한 글"))
ok("강조한 표시도 안다", parse("**COMPLEX**").kind == "COMPLEX" and parse("NEEDS_MAIN.").kind == "NEEDS_MAIN" and parse("NEEDS_MAIN\n이유").kind == "NEEDS_MAIN")
ok("표시가 없어도 답을 잃지 않는다", parse("한라산이에요.") == Answer("ANSWER", "한라산이에요.", "한라산이에요."))
ok("한 줄에 붙여 써도 된다", parse("ANSWER: 한라산이에요.").detail == "한라산이에요.")
ok("본문에 나온 말에 속지 않는다", parse("ANSWER\nNEEDS_MAIN 은 표시의 이름이고 COMPLEX 도 그렇다.").kind == "ANSWER")
ok("빈 답은 실패다", parse("").kind == parse("ANSWER\n").kind == parse(None).kind == "FAILED")
ok("말할 글에 주소와 기호가 없다", speakable("## 제목\n- **하나** [링크](https://a.b/c) https://x.y\n| 표 |\n") == "제목 하나 링크")
ok("말할 글은 세 문장까지", speakable("하나다. 둘이다. 셋이다. 넷이다.") == "하나다. 둘이다. 셋이다.")
class Fake(P.KINDS["pi"]):
    models = ("small", "big")
    async def run(self, task, big, rules, cwd, read): used.append(self.models[big]); asked.append(rules); return "x", left.pop(0)
    async def done(self, id, answered): ended.append(answered)
def run(*said):
    global used, left, asked, ended; used, left, asked, ended = [], list(said), [], []
    return asyncio.run(P.Parallel(worker=Fake()).ask("일")).kind, used
A = "ANSWER\n답이다."
ok("가벼운 일은 한 번에", run(A) == ("ANSWER", ["small"]) and ended == [True] and "COMPLEX" in asked[0])
ok("어려운 일은 큰 모델로", run("COMPLEX", A) == ("ANSWER", ["small", "big"]) and ended == [False, True] and "COMPLEX" not in asked[1])
ok("실패하면 한 번만 더", run("", "") == ("FAILED", ["small", "big"]))
ok("못 하는 일은 바로 돌려준다", run("NEEDS_MAIN") == ("NEEDS_MAIN", ["small"]))
def made(name, **env):
    os.environ.update(env)
    try: return P.make(name)
    finally: [os.environ.pop(k) for k in env]
ok("하네스를 고르고 모델을 바꾼다", made("pi").models == P.KINDS["pi"].models and made("claude", PARALLEL_MODEL="m").models == ("m", "opus"))
def picks(*commands, harness=""):
    """창에서 도는 프로그램이 차례로 이럴 때 고르는 일꾼"""
    left, real, P.HARNESS = list(commands), P.subprocess.run, harness
    P.subprocess.run = lambda *a, **k: subprocess.CompletedProcess(a, 0, left.pop(0) + "\n")
    try: team = P.Parallel(pane="%1"); return [team.pick().name for _ in commands]
    finally: P.subprocess.run, P.HARNESS = real, ""
ok("부른 하네스를 따르고, 바뀌면 따라간다", picks("claude", "pi", "claude") == ["claude", "pi", "claude"])
ok("모르는 프로그램이면 pi", picks("zsh", "") == ["pi", "pi"])
ok("PARALLEL_HARNESS 가 이긴다", picks("claude", harness="pi") == ["pi"] and picks("pi", harness="claude") == ["claude"])

def follow(*events):
    async def lines():
        for e in events: yield json.dumps(e).encode()
        yield b"not json"
    out = io.StringIO(); return asyncio.run(P.KINDS["pi"]().follow(lines(), out)), out.getvalue()
delta = lambda kind, t: {"type": "message_update", "assistantMessageEvent": {"type": kind, "delta": t}}
end = lambda *c, **k: {"type": "message_end", "message": {"role": "assistant", "content": list(c), **k}}
said = {"type": "text", "text": "답\x1b]0;x\x07"}
got, seen = follow(delta("thinking_delta", "생각"), end({"type": "text", "text": "볼게요"}, {"type": "toolCall"}), {"type": "tool_execution_start", "toolName": "web_search", "args": {"query": "날씨\x1b[2J"}}, delta("text_delta", said["text"]), end(said))
ok("Pi: 하는 일을 보여 주고 마지막 답만 돌려준다", got == (said["text"], "") and all(x in seen for x in ("생각", "web_search", "날씨", "답")))
ok("Pi: 웹의 글이 칸의 터미널을 건드리지 못한다", "\x1b[2J" not in seen and "\x1b]0" not in seen and "\x07" not in seen)
ok("Pi: 실패하면 이유를 안다", follow(end(errorMessage="no key"))[0] == ("", "no key"))

# lookup.ts: Pi 일꾼의 도구 (모델도 웹도 쓰지 않는다)
JS = """import * as L from "./lookup.ts"; const on = {}, tools = {}; L.default({ registerTool: (t) => (tools[t.name] = t), on: (n, f) => (on[n] = f) });
const no = async (u) => L.open(new URL(u)).then(() => false, () => true), call = (toolName, path) => on.tool_call({ toolName, input: { path } }, { cwd: process.argv[2] });
const vom = 'x\\n    heading "Title"\\n      @e1 link "Title" [→ d.com]\\n      @e2 link "www.a.org/b/" [→ d.com]\\n      StaticText "2026-12-08T00:00:00.0"\\n    @e3 link "About it"';
console.log(JSON.stringify({ names: Object.keys(tools), found: L.results(vom), text: L.readable("<head><title>t</title></head><p>하나 &amp; 둘</p><script>x</script>"),
  inside: (await Promise.all(["http://127.0.0.1/", "http://192.168.0.1/", "http://localhost:8790/", "http://[::1]/", "http://[::ffff:10.0.0.1]/", "file:///etc/hosts"].map(no))).every(Boolean), outside: await no("http://1.1.1.1/"),
  ok: !call("read", "a.txt") && !call("grep"), blocked: ["../x", "/etc/hosts", "~/.env", ".env", "link", "none"].every((p) => call("read", p)?.block),
  grep: on.tool_result({ toolName: "grep", content: [{ type: "text", text: "a.txt:1: x\\n.env:1: KEY\\nb/.env.local-2- KEY" }] }).content[0].text }));"""
pi = shutil.which("pi")
if pi:
    here, home = Path(__file__).resolve().parent, Path(pi).resolve()
    while home.name != "pi-coding-agent": home = home.parent
    with tempfile.TemporaryDirectory() as d:
        d = Path(d); (d / "node_modules/@earendil-works").mkdir(parents=True); (d / "dir").mkdir(); (d / "x").write_text("x")
        (d / "node_modules/@earendil-works/pi-ai").mkdir(); (d / "node_modules/@earendil-works/pi-ai/package.json").write_text('{"type":"module","main":"i.js"}')
        (d / "node_modules/@earendil-works/pi-ai/i.js").write_text("export const Type = new Proxy({}, { get: () => (x) => x });")
        for n in ("a.txt", ".env"): (d / "dir" / n).write_text("x")
        (d / "dir/link").symlink_to("../x"); shutil.copy(here / "lookup.ts", d); (d / "t.mjs").write_text(JS)
        r = subprocess.run(["node", "--no-warnings", "t.mjs", str(d / "dir")], cwd=d, capture_output=True, text=True)
    t = json.loads(r.stdout) if r.returncode == 0 else print(r.stderr[-800:]) or {}
    ok("Pi: 검색 결과를 읽는다", t.get("names") == ["web_search", "web_fetch"] and t.get("found") == "Title\n  https://www.a.org/b/  (2026-12-08)\n  About it" and t.get("text") == "하나 & 둘")
    ok("Pi: 집 안 주소는 열지 않는다", t.get("inside") and t.get("outside") is False)
    ok("Pi: 폴더 밖과 .env 는 못 읽는다", t.get("ok") and t.get("blocked") and t.get("grep") == "a.txt:1: x")
else: print("- pi 가 없어 lookup.ts 는 건너뛴다")
raise SystemExit(bool(bad))
