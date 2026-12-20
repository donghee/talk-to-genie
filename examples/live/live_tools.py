"""라이브 도구의 관리: 바로가기를 찾아 라이브 모델에게 알리고, 부르면 실행하고, 결과와 걸린 시간을 남긴다. 하네스(Claude Code, Pi)를 거치지 않아 빠르다.
실제로 하는 일은 여기 없다. 모두 ~/.config/talk-to-genie/shortcuts (GENIE_SHORTCUTS) 의 실행 파일이 한다.

    지니(live.py) → live_tools.py(찾기, 묻기, 실행, 기록) → 바로가기(media, login, show, android, home …) → 명령

실행 파일의 머리 주석이 곧 설명이다:
    # genie: 하는 일                         이것이 있는 파일만 실행한다
    # genie-arg: 이름[!] 형 설명             인자마다 한 줄. 있으면 파일 이름이 그대로 도구가 된다. 없으면 shortcut 도구가 말 하나(arg)를 넘긴다
                                            ! 는 꼭 있어야 하는 것. 형: text, number, yes, 또는 고를 값(a|b|c)
    # genie-confirm: yes                    사용자에게 묻고 나서만 한다. 일부만 물어야 하면 파일이 4 로 끝나면 된다
시험: test_live_tools.py, 바로가기의 시험은 그 폴더의 _test_tools.py"""
import asyncio, json, logging, os, re, time
from pathlib import Path

log = logging.getLogger("live")
SHORTCUTS = Path(os.environ.get("GENIE_SHORTCUTS") or Path.home() / ".config/talk-to-genie/shortcuts")
CONFIRM, TIMEOUT = 4, 180
ASK = "되돌리기 어려운 일이라 하지 않았다. 무엇을 할지 사용자에게 한 문장으로 묻고, 그러라고 하면 confirmed 를 true 로 다시 불러라"


# ── 찾기 ──────────────────────────────────────────────────
def shortcuts():
    """{이름: {what: 설명, confirm: 물어야 하는가, args: [(이름, 꼭, 형, 설명)]}}. 부를 때마다 새로 읽는다."""
    got = {}
    for f in sorted(SHORTCUTS.glob("*")) if SHORTCUTS.is_dir() else []:
        if not (f.is_file() and os.access(f, os.X_OK)): continue
        head = f.read_bytes()[:8000].decode(errors="replace")
        if m := re.search(r"^#\s*genie:\s*(.+)$", head, re.M):
            got[f.name] = {"what": m[1].strip(), "confirm": bool(re.search(r"^#\s*genie-confirm:\s*yes", head, re.M | re.I)),
                           "args": [(n, bool(must), kind, what) for n, must, kind, what in re.findall(r"^# genie-arg: (\w+)(!?) (\S+) ?(.*)$", head, re.M)]}
    return got

def tools(): return {n: s for n, s in shortcuts().items() if s["args"]}      # 인자를 적어 둔 것은 그 이름의 도구
def names(): return {"shortcut", *tools()}

def listing():
    return "; ".join(f"{n}: {s['what']}" + (" (묻고 나서)" if s["confirm"] else "") for n, s in shortcuts().items() if not s["args"]) or "아직 없다"


# ── 라이브 모델에게 알리기 ────────────────────────────────
def declare(name, what, args):
    def prop(kind, about):
        p = {"type": {"number": "INTEGER", "yes": "BOOLEAN"}.get(kind, "STRING")}
        return p | ({"enum": kind.split("|")} if "|" in kind else {}) | ({"description": about} if about else {})
    return {"name": name, "behavior": "NON_BLOCKING", "description": what,
            "parameters": {"type": "OBJECT", "properties": {n: prop(k, d) for n, _, k, d in args}, "required": [n for n, must, *_ in args if must]}}

def declarations():
    """접속할 때마다 만든다: 바로가기를 더하거나 고치면 다음 접속부터 들어간다."""
    return [declare(n, s["what"], s["args"]) for n, s in tools().items()] + [
        declare("shortcut", "사용자가 미리 만들어 둔 바로가기를 실행한다(ask_claude 보다 훨씬 빠르다). 맞는 바로가기가 있으면 이것을 먼저 쓴다. 지금 있는 것: " + listing(),
                [("name", False, "text", "바로가기 이름. 비우면 목록"), ("arg", False, "text", "넘길 말이 있으면"),
                 ("confirmed", False, "yes", "'묻고 나서'인 것을 사용자가 그러라고 했을 때만 true")])]


# ── 실행 ──────────────────────────────────────────────────
async def run(path, argv, target=""):
    """(끝난 코드, 출력). 셸을 거치지 않는다: 인자는 글자 그대로 간다. TMUX_PANE 은 떠 있는 칸을 띄울 자리."""
    p = await asyncio.create_subprocess_exec(str(path), *argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT, stdin=asyncio.subprocess.DEVNULL,
                                             env={**os.environ, **({"TMUX_PANE": target} if target else {})})
    try: out, _ = await asyncio.wait_for(p.communicate(), TIMEOUT)
    except asyncio.TimeoutError:
        p.kill(); await p.wait(); return -1, f"{TIMEOUT}초 안에 끝나지 않았다"
    return p.returncode, out.decode(errors="replace").strip()

def argv(spec, given):
    """적어 둔 인자만 넘긴다: 꼭 있어야 하는 것은 자리로, 나머지는 --이름=값, yes 는 --이름."""
    given = {k: v for k, v in given.items() if v is not None and v is not False and v != ""}      # 0 은 남긴다
    more = [f"--{n}" if k == "yes" else f"--{n}={given[n]}" for n, must, k, _ in spec if not must and n in given]
    return [*more, "--", *(str(given[n]) for n, must, *_ in spec if must and n in given)]

async def call(name, args, target=""):
    """live.py 가 부른다. name 은 names() 의 하나."""
    given, every = dict(args or {}), shortcuts()
    if name == "shortcut":
        name, arg = given.get("name", ""), str(given.get("arg") or "").strip()
        if name not in every: return (f"'{name}' 바로가기는 없다. " if name else "") + "실행할 수 있는 바로가기: " + listing()
        todo = [arg] if arg else []
    elif name in every: todo = argv(every[name]["args"], given)
    else: return "없는 도구다"
    if every[name]["confirm"] and given.get("confirmed") is not True: return ASK
    start = time.monotonic(); code, out = await run(SHORTCUTS / name, todo, target)
    log.info("live tool %s %s -> %s (%.1f s)", name, json.dumps(todo, ensure_ascii=False)[:120], code, time.monotonic() - start)
    if code == CONFIRM: return f"{ASK}. {out}"
    return (out[-3000:] or "끝났다") if code == 0 else f"실패했다(코드 {code}). 출력:\n{out[-3000:]}"
