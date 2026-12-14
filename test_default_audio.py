"""기본 출력·입력을 바꾸고 돌리는 규칙. 진짜 소리 장치는 건드리지 않는다 (pactl 을 가짜로 바꾼다).  python3 test_default_audio.py"""
import asyncio, json, os, sys, tempfile, time
d = tempfile.TemporaryDirectory(); os.environ["GENIE_AUTO_DEFAULT_DIR"] = d.name; sys.dont_write_bytecode = True
import default_audio as m
D, IN, ids, HERE = {"sink": "shure", "source": "shure_mic"}, {}, iter(range(8, 99)), set()      # IN: {번호: 마이크를 이은 곳}
NAMES = {"walkie_mic_sink": "7", "live_mic": "9"}

async def pactl(*a):
    if a[0].startswith("get-default-"): return D[a[0][12:]]
    if a[0].startswith("set-default-"): D[a[0][12:]] = a[1]; return ""
    return "\n".join(f"{i}\t{n}" for n, i in NAMES.items()) if a[-1] == "sinks" else json.dumps([{"index": i, "sink": int(NAMES[n]), "properties": {"application.name": "genie-local" if i in HERE else "genie-web"}} for i, n in IN.items()])
m.pactl = pactl
W, L = "walkie_mic_sink", "live_mic"
async def join(mic): await m.use(mic); i = next(ids); IN[i] = mic; return i
async def leave(i, old=True):
    IN.pop(i, None)
    for k in ("sink", "source"):
        if old and m.saved(k).exists(): os.utime(m.saved(k), (time.time() - 60,) * 2)      # 이어진 지 오래됐다
    await m.release(0)
now = lambda: (D["sink"], D["source"])
ORIG, WALKIE = ("shure", "shure_mic"), ("walkie_speaker", "walkie_mic")

async def main():
    r = {}
    w = await join(W); r["/term 이 이어지면 Walkie 로"] = now() == WALKIE
    w2 = await join(W); await leave(w); r["하나가 남아 있으면 그대로"] = now() == WALKIE
    await leave(w2); r["모두 끊기면 원래대로"] = now() == ORIG and not os.listdir(d.name)
    l = await join(L); r["/live 는 출력만 Live Speaker 로"] = now() == ("live_speaker", "shure_mic")
    w = await join(W); r["둘 다면 나중에 이어진 쪽으로"] = now() == WALKIE
    await leave(w); r["그쪽이 끊기면 남은 /live 로, 입력은 원래대로"] = now() == ("live_speaker", "shure_mic")
    w = await join(W); await leave(l); r["먼저 이어진 쪽이 끊기면 그대로"] = now() == WALKIE
    await leave(w); r["섞여 있다가 모두 끊겨도 원래대로"] = now() == ORIG and not os.listdir(d.name)
    w = await join(W); await leave(w, old=False); r["방금 이어지는 중이면 돌리지 않는다"] = now() == WALKIE
    D["sink"] = "hdmi"; await leave(0); r["그 사이에 사용자가 바꾼 것은 그대로"] = now() == ("hdmi", "shure_mic") and not os.listdir(d.name)
    D["sink"], D["source"] = WALKIE; l = await join(L); w = await join(W); await leave(l); await leave(w); r["talk-to-genie all 로 바꾼 것은 그대로"] = now() == WALKIE
    D["sink"], D["source"] = ORIG; w = await join(W); HERE.add(99); IN[99] = L; await leave(w); r["이 컴퓨터의 브라우저만 남으면 원래대로"] = now() == ORIG; IN.clear()
    D["sink"], D["source"] = ORIG; os.environ["GENIE_AUTO_DEFAULT"] = "0"; await join(W); r["GENIE_AUTO_DEFAULT=0 이면 안 한다"] = now() == ORIG
    for k, v in r.items(): print("✓" if v else "✗", k)
    sys.exit(not all(r.values()))
asyncio.run(main())
