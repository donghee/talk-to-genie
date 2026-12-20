# /// script
# requires-python = ">=3.11"
# dependencies = ["google-genai>=1.50"]
# ///
"""라이브 도구(live_tools.py). 찾기, 알리기, 묻기, 실행만 본다: 바로가기는 임시 폴더에 만든다. media 같은 바로가기의 시험은 그 폴더의 _test_tools.py.  uv run --script test_live_tools.py"""
import asyncio, os, sys, tempfile, types as T
from pathlib import Path
os.environ.setdefault("GENIE_LIVE_TARGET", "x"); sys.dont_write_bytecode = True
import live_tools as L

fail = []
def check(name, ok, got=""):
    print("✓" if ok else "✗", name, "" if ok else f"→ {str(got)[:300]}")
    if not ok: fail.append(name)

ECHO = 'for a; do echo "[$a]"; done; echo "pane=$TMUX_PANE"'
FILES = [("weather", "# genie: 오늘 날씨", ECHO, 0o755), ("order", "# genie: 다시 주문\n# genie-confirm: yes", ECHO, 0o755), ("plain", "# 설명 없음", ECHO, 0o755), ("noexec", "# genie: 실행 안 됨", ECHO, 0o644),
         ("player", "# genie: 틀기\n# genie-arg: action! play|stop\n# genie-arg: query text 찾을 말\n# genie-arg: level number\n# genie-arg: confirmed yes 그러라고 했을 때만", ECHO, 0o755),
         ("pay", "# genie: 누르기\n# genie-arg: what! text", "echo 결제하기; exit 4", 0o755), ("broken", "# genie: 고장", "echo 이유; exit 1", 0o755)]

async def main():
    with tempfile.TemporaryDirectory() as d:
        for name, head, do, mode in FILES:
            f = Path(d, name); f.write_text(f"#!/bin/sh\n{head}\n{do}\n"); f.chmod(mode)
        L.SHORTCUTS = Path(d)
        check("genie 주석이 있는 실행 파일만 찾는다", set(L.shortcuts()) == {"weather", "order", "player", "pay", "broken"}, L.shortcuts())
        check("인자를 적어 둔 것만 도구가 된다", L.names() == {"shortcut", "player", "pay"}, L.names())
        decl = {x["name"]: x for x in L.declarations()}; p = decl["player"]["parameters"]
        check("머리 주석이 도구 설명이 된다", p["required"] == ["action"] and p["properties"]["action"]["enum"] == ["play", "stop"] and p["properties"]["level"]["type"] == "INTEGER"
              and p["properties"]["confirmed"]["type"] == "BOOLEAN" and p["properties"]["query"]["description"] == "찾을 말", p)
        check("나머지는 shortcut 의 목록에", "weather: 오늘 날씨" in decl["shortcut"]["description"] and "player" not in decl["shortcut"]["description"], decl["shortcut"])
        r = await L.call("player", {"action": "play", "query": "--x; rm -rf ~", "level": 0, "confirmed": False, "extra": "z"}, "%9")
        check("적어 둔 인자만, 글자 그대로 (셸을 안 거친다)", r.splitlines() == ["[--query=--x; rm -rf ~]", "[--level=0]", "[--]", "[play]", "pane=%9"], r)
        r = await L.call("shortcut", {"name": "weather", "arg": "서울; rm -rf ~"}); check("shortcut 은 말 하나를 하나의 인자로", r.startswith("[서울; rm -rf ~]\npane="), r)
        r = await L.call("shortcut", {"name": "order"}); check("묻고 나서인 것은 confirmed 없이 안 한다", r == L.ASK, r)
        r = await L.call("shortcut", {"name": "order", "confirmed": True}); check("confirmed 면 한다", "pane=" in r, r)
        r = await L.call("pay", {"what": "x"}); check("4 로 끝나면 묻게 한다", L.ASK in r and "결제하기" in r, r)
        r = await L.call("shortcut", {"name": "broken"}); check("실패를 알린다", "코드 1" in r and "이유" in r, r)
        r = await L.call("shortcut", {"name": "../../bin/sh"}); check("목록에 없는 것은 실행하지 않는다", "없다" in r, r)

        # live.py 가 라이브 도구를 부른다
        import live
        names = {f.name for f in live.Live.config(T.SimpleNamespace(prompt="", handle=None)).tools[0].function_declarations}
        check("라이브 모델에 도구가 다 간다", L.names() | {"ask_claude", "call_phone"} <= names, names)

asyncio.run(main())
print("all passed" if not fail else f"{len(fail)} failed"); sys.exit(bool(fail))
