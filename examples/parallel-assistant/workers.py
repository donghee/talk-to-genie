"""일 하나를 맡는 하네스. Parallel(parallel.py)은 아래 세 가지만 안다. 하네스를 더하려면 Worker 를 물려받아 채우고 KINDS 에 넣는다.
  models             (먼저 보는 모델, 어려운 일을 넘겨받는 모델)
  run(...)           일을 하고 (번호, 쓴 글) 을 준다. 못 했으면 글이 비어 있다
  done(id, answered) 끝난 뒤에 치울 것"""
import asyncio, json, logging, os, re, shlex, tempfile, time
from pathlib import Path

LIMIT = 600                                              # 하나를 기다리는 시간(초)
KEEP = 10                                                # claude agents 에 남겨 두는 끝난 일의 수
AGENT_MODE = Path.home() / ".claude/skills/tmux/scripts/agent-mode"      # 칸을 여는 tmux 스킬. 설치하지 않았으면 이 저장소의 사본으로
if not AGENT_MODE.exists(): AGENT_MODE = Path(__file__).resolve().parents[2] / "skills/tmux/scripts/agent-mode"
AGENTS_MD = Path(__file__).resolve().parents[2] / "AGENTS.md"                    # 짧은 규칙. 일꾼 Pi 는 늘 이것을 갖고 시작한다
CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")      # 웹에서 온 글이 터미널을 건드리지 못하게 뺀다
log = logging.getLogger("live")

async def call(*cmd, cwd=None, env=None, limit=None, err=asyncio.subprocess.STDOUT):
    """(끝난 값, 출력, 오류 출력). limit 초가 지나거나 그만두게 하면 죽인다."""
    p = await asyncio.create_subprocess_exec(*cmd, cwd=cwd, env={**os.environ, **(env or {})}, stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=err)
    try: out, e = await asyncio.wait_for(p.communicate(), limit)
    except asyncio.TimeoutError: return None, "", "timeout"
    finally:
        if p.returncode is None: p.kill(); await p.wait()
    return p.returncode, out.decode(errors="replace"), (e or b"").decode(errors="replace")


class Worker:
    name, models = "", ("", "")
    def __init__(self, show="background", pane=""): self.show, self.pane = show, pane      # 칸의 모양, 칸을 열 tmux 창
    async def run(self, task, big, rules, cwd, read): raise NotImplementedError
    async def done(self, id, answered): pass

    async def open_pane(self, id, *command):
        """칸을 연다. 일이 끝나면 저절로 닫힌다. 못 열어도 일은 그대로 한다. command 가 없으면 Claude Code 의 세션 id 를 보여 준다."""
        if self.show not in ("float", "team") or not self.pane or not AGENT_MODE.exists(): return
        code, _, why = await call(AGENT_MODE, "show", self.show, id, *(["--", shlex.join(command) + "; sleep 3"] if command else []), env={"TMUX_PANE": self.pane}, err=asyncio.subprocess.PIPE)
        if code: log.warning("no pane for %s: %s", id, why.strip()[:200])


class Pi(Worker):
    """pi -p: 한 번 묻고 끝난다. 하는 일을 JSON 으로 흘려 주므로, 읽기 좋게 적어 두고 칸에서 tail 로 보여 준다.
    도구는 lookup.ts 의 것과, read 면 그 폴더를 읽는 것뿐이다."""
    name, models = "pi", ("deepseek/deepseek-flash", "deepseek/deepseek-v4-pro")

    def __init__(self, *a): super().__init__(*a); self.logs, self.past = tempfile.TemporaryDirectory(prefix="pi-worker-"), []

    async def run(self, task, big, rules, cwd, read):
        id, model = "pi-" + os.urandom(2).hex(), self.models[big]; log.info("job [%s %s] %s", id, model, task)
        p = await asyncio.create_subprocess_exec("pi", "-p", "--mode", "json", "--no-session", "--model", model, "--thinking", "medium" if big else "low",
            "--no-extensions", "-e", str(Path(__file__).resolve().parent / "lookup.ts"), "--no-skills", "--no-prompt-templates", "--no-context-files", "--no-mcp", "--no-approve",
            "--tools", "web_search,web_fetch" + ",read,grep,find,ls" * read, *(["--append-system-prompt", str(AGENTS_MD)] if AGENTS_MD.exists() else []), "--append-system-prompt", rules, "--", task,
            cwd=cwd, stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, limit=2 ** 25)
        f = Path(self.logs.name) / id; pane = err = None
        try:
            with f.open("w") as out:
                print(f"\033[1m{task}\033[0m\n\033[2m{model}\033[0m", file=out, flush=True)
                pane = asyncio.create_task(self.open_pane(id, "tail", "-n", "+1", "-f", "-s", "0.2", f"--pid={p.pid}", str(f))); err = asyncio.create_task(p.stderr.read())
                text, why = await asyncio.wait_for(self.follow(p.stdout, out), LIMIT); await p.wait()
        except asyncio.TimeoutError: text, why = "", "timeout"
        finally:
            if p.returncode is None: p.kill(); await p.wait()
            if pane: await pane
        if not text: log.warning("pi failed (%s): %s", id, (why or (await err).decode(errors="replace")).strip()[:300])
        return id, text

    async def follow(self, lines, out):
        """(마지막 답, 실패한 이유). 지나가는 일을 out 에 적는다: 생각은 흐리게, 도구는 색으로."""
        text = why = kind = ""
        async for line in lines:
            try: d = json.loads(line)
            except ValueError: continue
            e = d.get("assistantMessageEvent") or {}
            if e.get("type") in ("thinking_delta", "text_delta"):
                if kind != e["type"]: kind = e["type"]; out.write("\n\033[2m" if kind == "thinking_delta" else "\n\033[0m")
                out.write(CONTROL.sub("", e["delta"]))
            elif d.get("type") == "tool_execution_start":
                kind = "tool"; out.write(f"\n\033[0;36m{d['toolName']}\033[0m {CONTROL.sub('', ' '.join(str(v) for v in d['args'].values()))[:300]}\n")
            elif d.get("type") == "tool_execution_end" and d.get("isError"):
                out.write(f"\033[0;31mfailed\033[0m {CONTROL.sub('', ' '.join(c.get('text', '') for c in d['result'].get('content', [])))[:200]}\n")
            elif d.get("type") == "message_end" and d["message"].get("role") == "assistant":
                m = d["message"]; why = m.get("errorMessage") or ""
                text = "" if any(c["type"] == "toolCall" for c in m["content"]) else "\n".join(c["text"] for c in m["content"] if c["type"] == "text").strip()
            else: continue
            out.flush()
        out.write("\033[0m\n"); return text, why

    async def done(self, id, answered):
        self.past.append(id)
        while len(self.past) > KEEP: (Path(self.logs.name) / self.past.pop(0)).unlink(missing_ok=True)


class Claude(Worker):
    """claude --bg: Claude Code 의 백그라운드 세션. claude agents 와 tmux 칸에서 볼 수 있다. cwd 는 Claude Code 에서 신뢰한다고 한 폴더여야 한다."""
    name, models = "claude", ("haiku", "opus")      # 가장 새로운 것. 전체 이름(claude-haiku-5-5)도 된다

    def __init__(self, *a): super().__init__(*a); self.past = []

    async def claude(self, *a, cwd=None):
        """claude 명령의 출력. ANTHROPIC_API_KEY 가 있으면 구독 대신 API 요금이 나가므로 비운다."""
        return (await call("claude", *a, cwd=cwd, env={"ANTHROPIC_API_KEY": ""}))[1]

    async def state(self, id):
        """(끝났는가, 세션 id). 짧게 답하고 끝나도 state 는 working 으로 남을 때가 있어서 status 도 본다."""
        try: return next(((a.get("state") in ("done", "blocked", "failed", "stopped") or a.get("status") == "idle", a["sessionId"]) for a in json.loads(await self.claude("agents", "--json", "--all")) if a.get("id") == id), (False, ""))
        except (ValueError, KeyError): return False, ""

    def answer(self, sid):
        """마지막 답. 끝난 답만 주는 명령이 없어서 ~/.claude/projects 의 대화 기록을 읽는다(공식 문서에 없는 파일)."""
        out = []
        for f in (Path.home() / ".claude/projects").glob(f"*/{sid}.jsonl") if sid else []:
            for line in f.open(errors="replace"):
                try: d = json.loads(line); parts = d["message"]["content"] if d.get("type") == "assistant" else []
                except (ValueError, KeyError, TypeError): continue
                for c in parts:
                    if c.get("type") == "tool_use": out = []          # 도구를 쓴 뒤의 글만 마지막 답이다
                    elif c.get("type") == "text": out.append(c["text"])
        return "\n".join(out).strip()

    async def run(self, task, big, rules, cwd, read):
        start, text, idle, model = time.monotonic(), "", 0, self.models[big]; tools = "Read,Grep,Glob," * read + "WebSearch,WebFetch"
        out = await self.claude("--bg", "--name", f"{model}: {' '.join(task.split())[:40]}", "--model", model, "--effort", "medium" if big else "low", "--restricted", "--tools", tools, "--allowedTools", tools,
                                "--disallowedTools", "Read(**/.env*)", "--strict-mcp-config", "--disable-slash-commands", "--append-system-prompt", rules, "--", task, cwd=cwd)
        if not (m := re.search(r"backgrounded · (\w+)", out)): log.warning("could not start: %s", out.strip()[:300]); return "", ""
        id = m[1]; log.info("job [%s %s] %s", id, model, task)
        try:
            await self.open_pane(id)
            while time.monotonic() - start < LIMIT:
                await asyncio.sleep(0.4); ended, sid = await self.state(id); idle = idle + 1 if ended else 0
                if ended and (text := self.answer(sid)) or idle > 12: break      # 막 떴을 때도 잠깐 idle 이라 답이 있어야 끝난 것이다. 5초쯤 답이 없으면 실패
        finally: await self.claude("stop", id)      # 끝난 뒤에도 메모리를 차지한다. 멈춰도 claude agents 에는 남는다
        return id, text

    async def done(self, id, answered):
        if answered: self.past.append(id)
        elif id: await self.claude("rm", id)
        while len(self.past) > KEEP: await self.claude("rm", self.past.pop(0))


KINDS = {k.name: k for k in (Pi, Claude)}
