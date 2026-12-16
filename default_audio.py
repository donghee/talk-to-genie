"""누가 이어져 있는 동안만 리눅스의 기본 출력과 입력을 그쪽 장치로 바꾼다. 모두 끊기면 원래대로 돌린다.

  /, /term, 워키토키 전화  기본 출력 Walkie Speaker, 기본 입력 Walkie Mic (Claude Code 음성 입력이 기본 입력을 듣는다)
  /live, 라이브 전화       기본 출력 Live Speaker. 입력은 그대로 둔다 (라이브 모델은 Live Mic 을 바로 듣는다)
이 컴퓨터의 브라우저로 이은 것(LOCAL)은 치지 않는다: 그 브라우저의 소리와 마이크가 제자리로 되돌아와 맴돌기 때문이다.
둘 다 이어져 있으면 나중에 이어진 쪽을 쓴다. 페이지 서버(server.py)와 전화 서버(phone_server.py)가 함께 쓴다. 끄기: GENIE_AUTO_DEFAULT=0

원래 장치는 prev-auto-sink, prev-auto-source 에 적는다. talk-to-genie sound browser 가 쓰는 prev-default-* 와 따로다: sound browser 로 바꾼 것은 끊겨도 그대로 둔다."""
import asyncio, json, logging, os, time
from pathlib import Path

USES = {"walkie_mic_sink": {"sink": "walkie_speaker", "source": "walkie_mic"}, "live_mic": {"sink": "live_speaker"}}      # 마이크 소리를 트는 곳: 기본으로 삼을 장치
DIR = Path(os.environ.get("GENIE_AUTO_DEFAULT_DIR") or Path(__file__).resolve().parent)
LOCAL = "genie-local"      # 이 컴퓨터의 브라우저에서 온 마이크의 이름 (PipeWire 에 보이는 것)
WAIT = 5      # 끊긴 뒤 이만큼 기다렸다가 돌린다(초). 페이지는 잠깐 끊겨도 저절로 다시 붙는다
log = logging.getLogger("talk-to-genie")
tasks = set()


async def pactl(*a):
    p = await asyncio.create_subprocess_exec("pactl", *a, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
    out, _ = await p.communicate()
    return out.decode(errors="replace").strip() if p.returncode == 0 else None


def on(mic): return mic in USES and os.environ.get("GENIE_AUTO_DEFAULT") != "0"
def saved(kind): return DIR / ("prev-auto-" + kind)
def ours(kind): return {u[kind] for u in USES.values() if kind in u}


async def connected(local=False):
    """지금 마이크를 이은 곳들, 나중에 이어진 것이 뒤로. 모르면 None. local: 이 컴퓨터의 브라우저도 넣는다."""
    sinks, inputs = await pactl("list", "short", "sinks"), await pactl("-f", "json", "list", "sink-inputs")
    if sinks is None or inputs is None: return None
    name = {f[0]: f[1] for l in sinks.splitlines() if len(f := l.split("\t")) > 1}
    try: found = sorted((i["index"], name.get(str(i["sink"])) or "") for i in json.loads(inputs) if local or i["properties"].get("application.name") != LOCAL)      # 번호는 이어진 차례로 커진다
    except (ValueError, KeyError, TypeError): return None
    return [n for _, n in found if n in USES]


async def original_mic():
    """사용자가 원래 쓰던 마이크의 보이는 이름. 이 컴퓨터의 브라우저가 우리 장치를 잡았을 때 대신 열 것."""
    f = saved("source"); cur = f.read_text().strip() if f.exists() else await pactl("get-default-source")
    try: return next(s["description"] for s in json.loads(await pactl("-f", "json", "list", "sources") or "[]") if s["name"] == cur and cur not in ours("source"))
    except (ValueError, KeyError, StopIteration): return ""


async def change(kind, to, cur):
    if await pactl("set-default-" + kind, to) is None: log.warning("기본 %s 을 %s 로 바꾸지 못함", kind, to); return False
    for _ in range(20):      # WirePlumber 가 조금 늦게 반영한다
        if await pactl("get-default-" + kind) == to: break
        await asyncio.sleep(0.1)
    log.info("기본 %s: %s -> %s", {"sink": "출력", "source": "입력"}[kind], cur, to); return True


async def use(mic):
    """이어지기 직전에 부른다."""
    if not on(mic): return
    for kind, to in USES[mic].items():
        try:
            cur, f = await pactl("get-default-" + kind), saved(kind)
            if not cur: continue
            if cur in ours(kind):
                if not f.exists(): continue      # talk-to-genie sound browser 로 바꾼 것
                f.touch()                        # 방금 누가 이어졌다는 표시: 다른 연결이 끊기며 돌리지 않게
                if cur != to: await change(kind, to, cur)
                continue
            f.write_text(cur + "\n")
            if not await change(kind, to, cur): f.unlink(missing_ok=True)
        except OSError as e: log.warning("기본 장치를 바꾸지 못함: %s", type(e).__name__)


async def release(wait=WAIT):
    """끊긴 뒤에 부른다. 남은 연결이 있으면 그쪽 장치로, 없으면 원래 장치로."""
    await asyncio.sleep(wait)
    for kind in ("sink", "source"):
        try:
            f = saved(kind)
            if not f.exists() or time.time() - f.stat().st_mtime < WAIT - 1 or (who := await connected()) is None: continue
            cur, left = await pactl("get-default-" + kind), [USES[m][kind] for m in who if kind in USES[m]]
            if cur not in ours(kind): f.unlink(missing_ok=True); continue      # 그 사이에 사용자가 다른 것으로 바꿨다
            if left:
                if left[-1] != cur: await change(kind, left[-1], cur)
                continue
            prev = f.read_text().strip(); f.unlink(missing_ok=True)
            await change(kind, prev, cur)
        except OSError as e: log.warning("기본 장치를 돌리지 못함: %s", type(e).__name__)


def release_later(mic="walkie_mic_sink", wait=WAIT):
    if not on(mic): return
    t = asyncio.ensure_future(release(wait)); tasks.add(t); t.add_done_callback(tasks.discard)
