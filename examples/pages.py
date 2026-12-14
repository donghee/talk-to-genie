# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["aiortc>=1.17", "aiohttp>=3.9", "fonttools>=4.40", "brotli"]
# ///
"""한 서버에서 주소로 화면을 고른다:  / = WebRTC(talk-to-genie),  /term = 터미널(talk-to-genie term),  /phone = 070 전화(talk-to-genie phone),
/live = /term 과 같은 화면인데 라이브 모델과 바로 대화한다(talk-to-genie live 가 켜져 있을 때). 소리 장치도 따로다:
/live 는 "Live Speaker"와 "Live Mic", 나머지는 Walkie Speaker 와 Walkie Mic.
전화는 /phone/options 에서 고른 쪽(워키토키나 라이브)의 장치를 쓴다

talk-to-genie term, talk-to-genie phone, talk-to-genie live 가 이 서버를 띄운다. 로그인은 없다: 이 주소에 닿는 사람은 누구나 터미널을 쓸 수 있다.
"""
import base64, io, json, os, re, sys, wave
from urllib.parse import urlsplit

HERE = os.path.dirname(os.path.abspath(__file__))
for k in ("TARGET", "READONLY"):      # talk-to-genie term 으로 켰을 때의 대상을 전화 페이지 모듈에도 넘긴다
    if os.environ.get("GENIE_TERM_" + k): os.environ.setdefault("GENIE_PHONE_" + k, os.environ["GENIE_TERM_" + k])
sys.path.insert(0, os.path.join(HERE, "phone"))
import phone_page as phone
from aiohttp import web
sys.path.insert(0, os.path.dirname(HERE))
import voice_tap as rtc_voice_tap
term, rtc = phone.term, phone.term.rtc

PHONE_PAGE = (phone.PAGE.replace("fetch('/phone',", "fetch('/phone/status',")   # /phone 은 이제 페이지다
              .replace('<p id="n"></p>', '<div><p id="n"></p><a id="o" href="/phone/options">Phone options</a></div>', 1)
              .replace("</style>", "#o{display:inline-block;padding:.4rem 0;font-size:.9rem;color:#8ab4f8}</style>", 1))
assert all(x in PHONE_PAGE for x in ("/phone/status", 'id="o"', "#o{"))

HINT = "<b>Speak after the rising chime.</b> It is not always listening."
LIVE_HINT = """<span id="lh"><b>Just talk.</b> Say “그만”, “멈춰” or “잠깐만” to stop the answer.</span>
<span id="lw">Tap the circle to talk here.</span>
<span id="lq"><a id="lp" hidden></a> <a href="/phone/options" target="_blank">Phone options</a></span>"""      # 새 탭: 이 탭에서 하던 대화가 끊기지 않게
LIVE_CSS = """#n span{display:block}#lw,#lq{font-size:.82rem;color:#999}#lw{margin:.2rem 0 .4rem}#lq a{color:#8ab4f8}
#n #lp{display:inline-block;margin-right:.6rem;padding:.25rem .75rem;border-radius:1rem;background:#1f6f3a;color:#fff;text-decoration:none;white-space:nowrap}
#n #lp.busy{background:#b26a00}#n #lp[hidden]{display:none}
"""
def silence():
    """소리 없는 0.5초 WAV 를 data: 주소로(5 KB)"""
    b = io.BytesIO()
    with wave.open(b, "wb") as w: w.setparams((1, 1, 8000, 0, "NONE", None)); w.writeframes(b"\x80" * 4000)      # 8비트 WAV 는 128 이 무음
    return "data:audio/wav;base64," + base64.b64encode(b.getvalue()).decode()


LIVE_JS = """<script>(()=>{      // 앞 스크립트의 이름과 겹치지 않게 묶는다
// 마이크가 켜진 채 이어져 있는 동안만(원이 파랄 때) 폰 화면이 저절로 꺼지지 않게: 무음을 되풀이해 틀고, 화면 켜 두기(Wake Lock)도 건다.
// iOS 는 소리만으로는 화면을 켜 두지 않는다. Wake Lock 은 https 와 iOS 16.4 부터이고, 페이지가 가려지면 풀려서 돌아올 때 다시 건다
const q=new Audio('SILENCE');q.loop=true;let lock=null,asking=false;
const talking=()=>t.className==='on'&&!!mic&&mic.getTracks().some(x=>x.readyState==='live');
async function awake(){
  if(!talking()){q.pause();const l=lock;lock=null;l&&l.release();return}
  if(q.paused)q.play().catch(()=>{});
  if(document.hidden||lock||asking||!navigator.wakeLock)return;
  asking=true;
  try{const l=await navigator.wakeLock.request('screen');
    if(talking()){lock=l;l.onrelease=()=>{if(lock===l)lock=null}}else l.release()}catch(e){}      // 저전력 모드에서는 거절될 수 있다
  asking=false}
t.addEventListener('click',()=>{if(want&&q.paused)q.play().then(awake,()=>{})});      // iOS: 누른 순간에 한 번 틀어 재생을 열어 둔다. 아직 이어지지 않았으면 awake 가 바로 멈춘다
new MutationObserver(awake).observe(t,{attributes:true,attributeFilter:['class']});      // 이어짐, 끊김, 끄기
document.addEventListener('visibilitychange',awake);setInterval(awake,5000);
const h=document.getElementById('lh'),w=document.getElementById('lw'),p=document.getElementById('lp'),on=h.innerHTML;
async function live(){let t='Server not reachable',d={};      // 라이브 모델이 꺼져 있으면 말해도 아무도 듣지 않으므로 알려 준다
  try{const r=await fetch('/live/status',{cache:'no-store'});if(r.ok){d=await r.json();t=d.on?on:'<b>Live is off.</b> Run talk-to-genie live on the computer.'}}catch(e){}
  p.hidden=!(d.number&&d.ready);p.className=d.busy?'busy':'';p.textContent=d.busy?'On a call':'☎ '+d.display;      // 누르면 바로 전화 앱이 걸 준비를 한다
  if(d.busy)p.removeAttribute('href');else p.href='tel:'+d.number;
  w.textContent='Tap the circle to talk here.'+(d.live?' A phone call joins this conversation:':'');
  if(h.dataset.t!==t){h.dataset.t=t;h.innerHTML=t}}
live();setInterval(live,5000);
})()</script></body>""".replace("SILENCE", silence(), 1)
LIVE_PAGE = (term.PAGE.replace("<title>Talk To Genie: Term</title>", "<title>Talk To Genie: Live</title>", 1)
             .replace(HINT, LIVE_HINT, 1).replace("</style>", LIVE_CSS + "</style>", 1).replace("</body>", LIVE_JS, 1)
             .replace("fetch('/offer',", "fetch('/offer?to=live',", 1))      # 라이브 전용 장치로 잇는다
assert all(x in LIVE_PAGE for x in ("Just talk.", "/live/status", "<title>Talk To Genie: Live</title>", "#lp.busy", "/offer?to=live", "data:audio/wav", "wakeLock"))

# /phone/options: 전화에 쓰는 것을 모은 페이지. 전화를 워키토키(/term 처럼 터미널의 Claude)로 할지 라이브(라이브 모델)로 할지도 여기서 고른다
PHONE_OPTIONS_PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Talk To Genie: Phone Options</title><style>
body{margin:0;background:#111;color:#eee;font:16px/1.5 system-ui,sans-serif}main{max-width:26rem;margin:0 auto;padding:1.5rem 1.2rem}
h1{font-size:1.3rem;margin:0 0 1.2rem}h2{font-size:1rem;margin:1.8rem 0 .3rem}p{margin:.2rem 0 .7rem;color:#aaa;font-size:.92rem}a{color:#8ab4f8}
#p{display:inline-block;padding:.6rem 1.2rem;border-radius:2rem;background:#1f6f3a;color:#fff;text-decoration:none}#p.busy{background:#b26a00}#p.off{background:#333;color:#999}
form{display:flex;gap:.5rem}input{flex:1;min-width:0;padding:.55rem .9rem;border:1px solid #444;border-radius:2rem;background:#000;color:#eee;font-size:16px}
button{padding:.55rem 1.1rem;border:0;border-radius:2rem;background:#2d5fb3;color:#fff;font-size:1rem}#m,#mm{min-height:1.5em;color:#ffb340}.k{display:flex;gap:.5rem;margin:.4rem 0}.k button{flex:1;padding:.7rem .6rem;border:2px solid #333;border-radius:.8rem;background:#1c1c1c;color:#bbb}
.k button[aria-checked=true]{border-color:#30d158;background:#1f6f3a;color:#fff}.k button:disabled{opacity:.6}[hidden]{display:none!important}
</style></head><body><main><h1>Phone options</h1>
<h2 id="kh">How to talk</h2><div class="k" role="radiogroup" aria-labelledby="kh"><button type="button" role="radio" id="walkie">Walkie-talkie</button><button type="button" role="radio" id="live">Live</button></div>
<p id="kt"></p><p id="mm" role="status"></p>
<h2>Call</h2><p>One call at a time.</p><a id="p" class="off">Checking…</a>
<h2>Be called</h2><p>Say “Call me” on the live page. It confirms the number, then rings you.</p>
<div id="reg" hidden><h2>Register your number</h2><p>Only registered numbers can be called.</p>
<form id="f" autocomplete="off"><input id="i" type="tel" inputmode="tel" maxlength="16" placeholder="010-0000-0000" aria-label="Phone number to register"><button>Add</button></form>
<p id="m" role="status"></p></div></main><script>
const $=x=>document.getElementById(x),p=$('p'),K=['walkie','live'];
const T={walkie:'Claude in the terminal answers, like on <a href="/phone">/phone</a>. Speak after the rising chime.',live:'The live model answers, like on <a href="/live">/live</a>. Just talk.'};
let setting=false;
function mode(d){const m=d.mode;for(const k of K){$(k).setAttribute('aria-checked',m===k);$(k).disabled=setting||!d.can_register}
  $('kt').innerHTML=(T[m]||'')+(m==='live'&&!d.live?' <b>Live is off now, so calls use walkie-talkie.</b>':'')}
for(const k of K)$(k).onclick=async()=>{setting=true;$('mm').textContent='…';
  try{const r=await fetch('/live/mode',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({mode:k})});$('mm').textContent=(await r.json()).message}
  catch(e){$('mm').textContent='Could not change'}setting=false;check()};
async function check(){let d={};try{const r=await fetch('/live/status',{cache:'no-store'});if(r.ok)d=await r.json()}catch(e){}
  const ok=d.number&&d.ready;$('reg').hidden=!d.can_register;mode(d);p.className=d.busy?'busy':ok?'':'off';
  p.textContent=d.busy?'On a call':ok?'☎ '+d.display:'Phone is off';if(ok&&!d.busy)p.href='tel:'+d.number;else p.removeAttribute('href')}
check();setInterval(check,5000);
$('f').onsubmit=async e=>{e.preventDefault();$('m').textContent='…';
  try{const r=await fetch('/live/numbers',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({number:$('i').value})}),d=await r.json();
    $('m').textContent=d.message;if(r.ok)$('i').value=''}catch(e){$('m').textContent='Could not register'}};
</script></body></html>"""


async def live_status(request):
    d = json.loads((await phone.phone(request)).text)
    return web.json_response({**d, "on": rtc_voice_tap.live_on(), "can_register": bool(d["number"]) and not term.READONLY})


MAX_NUMBERS = 5

async def register(request):
    """/phone/options 의 입력칸: 전화번호를 등록한다. 등록된 번호로는 전화를 걸 수 있고, 그 번호로 걸려 오는 전화도 받는다.
    로그인이 없으므로 더하기만 되고, 개수를 막고, 목록은 보여 주지 않는다. 지우기는 컴퓨터에서 auth.py owner-del."""
    say = lambda status, text: web.json_response({"message": text}, status=status)
    if term.READONLY: return say(403, "This page is view only")
    try: n = phone.auth.norm(str((await request.json())["number"]))
    except (ValueError, KeyError, TypeError): return say(400, "Enter a phone number")
    if not re.fullmatch(r"010\d{8}|02\d{7,8}|0[3-6][1-5]\d{7,8}|070\d{8}", n): return say(400, "Not a Korean phone number")      # 060 같은 유료 번호는 안 된다
    own = phone.auth.owners()
    if n in own: return say(200, "Already registered")
    if len(own) >= MAX_NUMBERS: return say(409, "Limit reached: remove one on the computer first")
    try: phone.auth.add_owner(n)
    except SystemExit: return say(400, "That number cannot be registered")      # 받을 070 번호 등
    rtc.log.info("번호 등록: 끝자리 %s, %s 에서", n[-4:], request.headers.get("X-Real-IP") or request.remote)
    return say(200, "Registered …" + n[-4:])


async def set_mode(request):
    """/phone/options 의 선택: 전화를 워키토키로 할지 라이브로 할지. 다음 통화부터 쓴다."""
    if term.READONLY: return web.json_response({"message": "This page is view only"}, status=403)
    try: m = (await request.json())["mode"]
    except (ValueError, KeyError, TypeError): m = None
    if m not in ("walkie", "live"): return web.json_response({"message": "Choose walkie or live"}, status=400)
    phone.auth.set_call_mode(m)
    rtc.log.info("전화 방식: %s, %s 에서", m, request.headers.get("X-Real-IP") or request.remote)
    return web.json_response({"message": "Saved. Used from the next call."})


def page(text):
    async def h(request): return web.Response(text=text, content_type="text/html", headers={"Cache-Control": "no-store"})
    return h


@web.middleware
async def same_origin(request, handler):
    """다른 웹사이트가 이 브라우저를 통해 소리나 터미널에 붙는 것을 막는다."""
    if request.path in ("/offer", "/tty/ws", "/live/numbers", "/live/mode") and urlsplit(request.headers.get("Origin", "")).netloc != request.host:
        raise web.HTTPForbidden()
    if request.path == "/offer" and request.query.get("to") != "live" and urlsplit(request.headers.get("Referer", "")).path.rstrip("/") == "/live":
        raise web.HTTPConflict(text="Reload the page")      # 장치를 나누기 전에 연 /live 페이지. 받으면 /term 처럼 Walkie Mic 에 붙는다
    return await handler(request)


def make_app():
    app = rtc.make_app()              # /, /offer, /ca.crt
    app.middlewares.extend([same_origin, term.voice_tap_on_connect])
    for path, h in (("/term", page(term.PAGE)), ("/phone", page(PHONE_PAGE)), ("/phone/status", phone.phone),
                    ("/live", page(LIVE_PAGE)), ("/live/status", live_status), ("/phone/options", page(PHONE_OPTIONS_PAGE)),
                    ("/tty/", term.term_page), ("/tty/ws", term.term_ws), ("/tty/v/{name}", term.term_file)):
        app.router.add_get(path, h)
    app.router.add_post("/live/numbers", register)
    app.router.add_post("/live/mode", set_mode)
    return app


if __name__ == "__main__":
    rtc.run(make_app())
