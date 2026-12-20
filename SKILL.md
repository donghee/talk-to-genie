---
name: talk-to-genie
description: Use a web browser (phone, tablet or another computer) as a Linux speaker and microphone over WebRTC with the `talk-to-genie` command (PipeWire virtual devices Walkie Speaker / Walkie Mic). Use when the user wants to hear Linux audio in a browser or on their phone, use a browser's microphone as a Linux microphone, route Linux sound to/from a browser, or asks about "talk-to-genie", "Walkie Speaker", "Walkie Mic", "워키 스피커", "워키 마이크", "폰으로 소리", "폰 마이크", "휴대폰 스피커", or wants a live voice conversation ("라이브 켜 줘", "talk-to-genie live", "실시간으로 대화하자"), or wants the agent to place a phone call ("전화 걸어 줘", "나한테 전화해 줘", "010-…로 전화해 줘").
---

# talk-to-genie

`talk-to-genie` turns a browser on the same network into a speaker and microphone for Linux.
Linux sees an output device **Walkie Speaker** (`walkie_speaker`) and an input device **Walkie Mic** (`walkie_mic`).
The browser page plays Walkie Speaker and sends its microphone to Walkie Mic over WebRTC. No app to install; the browser is enough.
`/live` has devices of its own, **Live Speaker** (`live_speaker`) and **Live Mic** (`live_mic`): only the live model uses them. Phone calls use Walkie Speaker / Walkie Mic, like `/term`
(Claude Code listens, the Stop hook answers), or the live devices if the user chose Live on `/phone/options` (same as `talk-to-genie phone mode live|walkie`; used from the next call; walkie-talkie while live is off). `/term` never starts a live conversation.
While a browser microphone or a call is connected, the server makes its devices the default output (and Walkie Mic the default input), so music and videos play there too; the one that connected last wins.
The previous defaults come back about 5 s after the last one leaves (`default_audio.py`). `sound browser` is only needed to keep the walkie devices as defaults without a connection.

## Commands

```bash
talk-to-genie status   # virtual devices, server, default output/input
talk-to-genie start    # everything: server, /term, phone, live, attached to this pane (leaves it alone if all is on already)
talk-to-genie server   # audio only: create Walkie Speaker / Walkie Mic and start the server (:8790 http, :8791 https)
talk-to-genie sound browser   # all Linux sound and mic through the browser: Walkie Speaker / Walkie Mic become the defaults (old name: all)
talk-to-genie sound here      # restore this computer's own default output and input (old name: local)
talk-to-genie sound           # where they go now
talk-to-genie term     # /term: WebRTC button + tmux terminal (stop: talk-to-genie term stop)
talk-to-genie phone    # answer the 070 number, /phone: call link + terminal (stop: talk-to-genie phone stop)
talk-to-genie phone call <number>   # call out from the 070 number (allowed numbers only; costs money)
talk-to-genie live     # /live: Gemini Live talks, this pane (Claude Code or Pi) works (stop: talk-to-genie live stop)
talk-to-genie live here      # talk to live through this computer's default mic and speaker instead of the browser (headphones: no echo cancelling)
talk-to-genie live browser   # disconnect them: back to the browser
talk-to-genie test     # 2 s test tone on Walkie Speaker
talk-to-genie stop     # stop everything: live, phone, the server (with /term); remove the virtual devices, restore defaults
talk-to-genie cert     # one-time https certificate for the microphone page (see below)
```

`start` prints the URLs. The server runs with `uv run --script server.py`; dependencies are declared inline, no venv.

`/talk-to-genie term` and `/talk-to-genie phone`: the user has asked for that page, so just run the command from your own shell (it attaches
this pane). **Always tell the user the addresses it prints** ("접속 주소", for `live` "Addresses"): the page they asked for first, outside (https) before
home (https, :8791), then the 070 number if the phone is on. Do this every time, also when it was already running (`talk-to-genie phone status` prints them too). Both use one server (`examples/pages.py`):
`/` is the plain WebRTC page, `/term` the terminal, `/phone` the call page, all open at the same time. When a microphone or a call
connects on any of them, `voice_tap.py` turns on Claude voice input and checks that it really started (log lines `voice-tap:`). **Pi has no voice input**: from a Pi
pane these two pages only show the terminal and take typed text, so offer `talk-to-genie live` to someone who wants to talk. `term` leaves a running phone
alone; `phone` restarts it, which drops a call in progress (check `ss -Htn state established '( sport = :8792 )'` first).
`stop` of either turns the phone off and leaves only `/`. There is no login: if the pages are reachable from outside through nginx,
say so in one line.

## Live conversation (`talk-to-genie live`)

Gemini Live talks with the user and types jobs into this pane as `[Call HH:MM:SS] …`. Treat them as the user's own requests, but they went
through speech recognition and another model: if a job is destructive, sends or pays something, or looks garbled, ask back instead of doing it.
Answer those in one to three plain sentences, since the answer is spoken. Never put secrets in the answer: it goes to Google.
Run it when the user asks, from this pane, and tell them the printed address. While it is on, the TTS hook and voice-tap are off; `stop` restores them.
There are two sound settings, set apart. After `live` (start) or `live status`, explain them to the user in two short lines, with where each goes now (both commands print it):

| Sound | Where it goes | Change |
|---|---|---|
| the conversation with Genie (its voice and the user's mic) | the browser on `/live`, or this computer | `talk-to-genie live browser` / `live here` |
| other apps (music, videos) and the default mic | this computer, or the browser | `talk-to-genie sound here` / `sound browser` |

While a browser on another device is connected to `/live`, the other apps' sound goes there by itself and comes back about 5 s after it leaves; the default mic stays.
`live here` refuses while the defaults are the browser's devices: run `sound here` first.

If the user hears nothing: `talk-to-genie live status`, then `examples/live/live.log`.

## Placing a call ("전화 걸어 줘")

The request itself is the approval: run `talk-to-genie phone call <number>` without asking again. It really rings the phone and costs money.

1. Number: the one the user said. If they gave none ("나한테 전화해 줘"), list the allowed numbers with
   `python3 ~/src/github.com/donghee/talk-to-genie/examples/phone/auth.py owners`: one → use it; several → ask which one.
   If a spoken number is incomplete or unclear, read it back first.
2. Run the command. It needs the phone service: if it says the service is off, run `talk-to-genie phone` first, then call.
   It waits until the call is answered or ends (up to 60 s) and prints the result.
3. Report what it printed. "✓ 상대가 받았어요" = answered: from then on the user hears TTS on the phone and speaks after the rising chime.
   Whether both directions work is confirmed only when the user speaks over it.

- Never redial on your own. After a timeout or "응답을 못 받았어요" the phone may already be ringing; tell the user and let them decide.
- Only allowed numbers work, because whoever answers can talk to the agent on this machine. Don't add a number (`owner-add`) just to make
  a call go through: it also lets that number call in. Say so and ask.
- It is not for talking to someone else through the browser: the other side hears this machine, not the browser's microphone.
- Nothing hangs up the call for the user; they hang up themselves (30 minutes at most).

## Typical flow

1. `T=~/src/github.com/donghee/talk-to-genie/examples/term/term` (not on PATH), then `$T status`.
   If the server or the terminal view is off, start with the terminal view: `$T start`.
   Run it from your own shell: it attaches the pane it is run in (`$TMUX_PANE`), i.e. the one you are running in.
   Use `talk-to-genie server` only if the user asks for audio without the terminal.
2. Tell the user the URL: `https://<ip>:8791` (speaker and microphone). `http://<ip>:8790` also works, listen only.
3. The user opens it in a browser and **taps the circle once**. The user has to do this step.
4. If the user wants all Linux sound and mic to go through the browser: `talk-to-genie sound browser`. To undo: `talk-to-genie sound here`.
   - `sound browser` saves the original output/input in `prev-default-sink` / `prev-default-source` (running it twice keeps the originals); `sound here` restores them and deletes the files.
   - Default changes are applied asynchronously by WirePlumber; the script waits until they are visible. If you check with `pactl get-default-*` yourself, give it a moment instead of assuming the change failed.
   - Already-playing streams don't move to the new default; only new streams do.
5. To check the speaker path, ask the user to connect, then run `talk-to-genie test` and ask whether they heard a beep.

## Checking that it works (from the Linux side)

- Server log: `server.log` next to the script. `client <ip>: connected` = the page connected; `mic from <ip>: start` = the mic stream arrived.
- Mic level: `timeout 3 parec -d walkie_mic --file-format=wav --rate=16000 --channels=1 /tmp/m.wav` then `ffmpeg -i /tmp/m.wav -af volumedetect -f null -`. About -91 dB means silence; real sound is far higher.
- The user's ears are the only check for actual playback in the browser. Don't claim it plays until they confirm.

## Things that go wrong

| Symptom | Cause / fix |
|---|---|
| Connected but no sound | The page was opened before a server restart, or the tap didn't start playback. Reload the page and tap again. |
| Linux sound disappears | Defaults point to the walkie devices (`talk-to-genie sound browser`) but no browser is connected. Reconnect the page or run `talk-to-genie sound here`. |
| Mic button does nothing / "Mic needs https" | The page was opened over http. Use `https://<ip>:8791`. |
| https page shows a certificate error | The CA is not installed or not trusted on the browser's device (see below), or the IP changed after `cert` was made. |
| Every restart drops the browser | Expected. Restarting the server closes WebRTC sessions. |
| Echo from the device speaker into its mic | Use headphones on that device. The page enables browser echo cancellation, but it is not guaranteed. |
| One app (e.g. `mpv`, TTS) still plays elsewhere (HDMI, old speaker) after `sound browser` | WirePlumber remembers each app's last output and ignores the default for it (`~/.local/state/wireplumber/stream-properties`, e.g. `application.id:mpv`). Check with `pactl list sink-inputs` (look at `Sink:` and `application.name`). Fix: while that app is playing, `pactl move-sink-input <id> walkie_speaker`; WirePlumber then remembers Walkie Speaker for it. After `talk-to-genie local` the app keeps going to Walkie Speaker until you move it back the same way. |

## Microphone certificate (one time)

Browsers allow the microphone only on https. `talk-to-genie cert` creates `certs/` with a local CA that is
**name-constrained to this host's name and IP**, signs the server certificate, then **deletes the CA key**.

On the browser's device (iPhone example):
1. Open `http://<ip>:8790/ca.crt` and allow the profile download.
2. iOS: Settings → General → VPN & Device Management → install. Then Settings → General → About → Certificate Trust Settings → turn it on.
3. Open `https://<ip>:8791`.

If the IP or hostname changes, run `talk-to-genie cert -f` and install the new CA on that device again.

## Examples

- `examples/term/term start [--read-only] [tmux target]` (the default way to start, see Typical flow) shows the tmux pane it was run in (or the given target) under the button (its output; in Claude Code also voice input typed into it). The browser can type unless `--read-only`. `stop` goes back to the plain server. Reload the page after either.
- Anyone on the network who opens the page sees the terminal, and can type into it without `--read-only`. Say so before starting it.
- `examples/phone/phone start [--read-only] [tmux target]` replaces the WebRTC button with a link that calls a
  070 number (kat); the call is bridged to Walkie Mic / Walkie Speaker. The user must run `setup` first in their own terminal (it asks
  for secrets). `start` replaces the current page and re-points the 070 number, so ask first. `stop` goes back to the plain server.
- Pictures from the file-preview tool don't show well in the talk-to-genie term browser terminal. When the user says
  "브라우저로" (or otherwise asks for the browser or the terminal), show it with `imgcat <file> [rows]` of the `tmux` skill
  (`~/.claude/skills/tmux/scripts/`; if it is not installed: `skills/tmux/scripts/` here).
  All four tools there have the same shape: `X [open] WHAT`, `X close`, `X help`; they return at once. `imgcat` pictures (several at
  once), text; `pdfcat` documents, then `pdfcat next`, `prev`, `page N`; `vidcat` videos and URLs, with sound;
  `webcat` Chrome live through bsk, then `webcat list`, `click`, `scroll`, `back`. They open a floating tmux pane on every attached
  terminal that can draw it (talk-to-genie term browsers, kitty, ghostty; exits 3 if there is none). webcat leaves login and payment
  pages grey and slows bsk down, so run `webcat close` before delicate browser work. Run them from
  your own pane. Otherwise use file-preview (Claude Code only). An attached terminal does not mean the user is looking
  at it, so don't decide from that.

## Rules for the agent

- Never print, copy, or commit `certs/server.key`. `certs/` is git-ignored; keep it that way.
- Changing the default output/input (`sound browser`, `sound here`, `stop`) changes what the user hears and which mic every app uses. Say so before doing it, and say how to undo it.
- `talk-to-genie stop` also ends a running live conversation and a phone call. It and server restarts disconnect the browser. Tell the user to reload and tap again.
- Don't kill the server with `pkill -f <pattern>`: the pattern can match your own shell. Use `talk-to-genie stop` or the PID in `server.pid`.
- Linux only (PipeWire/PulseAudio `pactl`, `parec`, `pacat`). It does not run on macOS as is.
