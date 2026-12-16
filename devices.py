"""가상 장치(Walkie, Live)를 쓸 때만 둔다: 아무도 안 이어져 있은 지 IDLE 초가 지나면 지우고, 누가 이어지기 직전에 다시 만든다.
만들고 지우는 일은 talk-to-genie devices up·down 이 한다. 페이지 서버가 지켜보고, 전화 서버도 통화 전에 ensure 를 부른다."""
import asyncio, logging, os, time
from pathlib import Path
import default_audio

IDLE = float(os.environ.get("GENIE_DEVICE_IDLE") or 600)      # 초. 0 이면 지우지 않는다
NAMES = {"walkie_speaker", "walkie_mic_sink", "live_speaker", "live_mic"}
SCRIPT = Path(__file__).resolve().parent / "talk-to-genie"
USED = default_audio.DIR / "devices.used"      # 마지막으로 쓴 때(파일의 시각). 전화 서버와 함께 쓴다
log = logging.getLogger("talk-to-genie")
lock = asyncio.Lock()


async def there():
    out = await default_audio.pactl("list", "short", "sinks")
    return None if out is None else NAMES <= {l.split("\t")[1] for l in out.splitlines() if "\t" in l}


async def script(what):
    p = await asyncio.create_subprocess_exec(str(SCRIPT), "devices", what, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
    return await p.wait() == 0


async def ensure():
    """이어지기 직전에 부른다. 장치가 없으면 만든다."""
    async with lock:
        USED.touch()
        if await there() is False: ok = await script("up"); log.info("가상 장치를 다시 만듦%s", "" if ok else " (실패)")


async def in_use():
    """브라우저나 전화가 쓰고 있거나, 사용자가 기본 장치로 쓰는 중인가 (talk-to-genie sound browser). 모르면 그렇다고 본다."""
    if await default_audio.connected(local=True) != []: return True
    for k in ("sink", "source"):
        if await default_audio.pactl("get-default-" + k) in default_audio.ours(k) | {None}: return True
    return False


async def watch(busy, removed):
    """busy: 이 서버에 이어진 브라우저가 있는가(듣기만 하는 것도). removed: 지우기 직전에 부른다."""
    if not IDLE: return
    USED.touch()
    while True:
        await asyncio.sleep(min(30, IDLE / 4))
        try:
            async with lock:
                if busy() or await in_use(): USED.touch(); continue
                if not USED.exists() or time.time() - USED.stat().st_mtime < IDLE or not await there(): continue
                removed(); ok = await script("down"); log.info("%.0f초 동안 연결이 없어 가상 장치를 지움%s", IDLE, "" if ok else " (실패)")
        except Exception as e: log.warning("가상 장치 확인 실패: %s %s", type(e).__name__, e)      # 이것 때문에 서버가 꺼지면 안 된다
