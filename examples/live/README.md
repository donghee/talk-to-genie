# talk-to-genie live

An experiment: **talk naturally, let Claude Code or Pi do the work.** [Gemini Live](https://ai.google.dev/gemini-api/docs/live) is in front and
holds the conversation. It finishes what it is saying, and while it speaks only 그만, 멈춰 or 잠깐(만) ("stop", "wait") cuts it off; with `GENIE_LIVE_INTERRUPT=1` anything you say does. When something needs the computer, it hands the job to
Claude Code or Pi in a tmux pane, keeps talking with you meanwhile, and tells you the result.

```
browser (/live, WebRTC)      ──▶ Live Mic ──▶ live.py ◀──▶ Gemini Live
             ▲                                  │   │ ask_claude · ask_quick · list_jobs · cancel_job · read_terminal · press_key · call_phone
             └───────── Live Speaker ◀──────┘   │   live tools: media · login · shortcut · show · android (done right here)
                                                 ▼
                                                 tmux pane: Claude Code or Pi
```

The audio works as in [talk-to-genie term](../term) (WebRTC), but on two virtual devices of its own. While `/live` is connected, Live Speaker is also the default output, so videos and music play there.

## Use

Needs what talk-to-genie term needs, plus `GEMINI_API_KEY`, looked up in this order: `.env` in this folder, `.env` at the top of the repository, the environment
(`chmod 600 .env`; git ignores it).

```bash
talk-to-genie live            # in the Claude Code or Pi pane (or: talk-to-genie live start <tmux target>); prints the address
talk-to-genie live status
talk-to-genie live log        # follow the conversation as text
talk-to-genie live show       # the conversation in a floating pane at the top right of this tmux window (close: live hide; on and off: live toggle). It opens by itself with live; GENIE_LIVE_SHOW=0 if you do not want it. On a small screen it is 5 lines at the top
talk-to-genie live stop       # back to Claude Code's own voice input
talk-to-genie live here       # talk through this computer's mic and speaker instead of the browser
talk-to-genie live browser    # back to the browser
```

`live here` connects this computer's default mic to Live Mic and Live Speaker to its default output, with two PipeWire loopbacks (other devices:
`GENIE_LIVE_HERE_MIC`, `GENIE_LIVE_HERE_SPEAKER`). Use headphones: unlike the browser, nothing cancels the echo, so with a loudspeaker the live model hears itself.
While it is connected the live model listens, as with the circle on the page; `live browser` or `live stop` disconnects it. It refuses while `sound browser` is on,
because this computer's defaults are then the browser's own devices.

Open `/live` over https, tap the circle, and talk. It is the `/term` page with another hint, which also says when live is off.
While you are connected with the microphone on, the page keeps the phone's screen on: it loops a silent sound and holds a screen wake lock (https, iOS 16.4 or later).
`talk-to-genie live` also turns on [talk-to-genie phone](../phone) if it is set up. A call reaches Claude Code in the pane, as on `/term` (walkie-talkie, the default), or Gemini (live): choose on `/phone/options` or with `talk-to-genie phone mode live`.
  `/phone/options` has that choice, the call link and a field to register a number (Korean numbers, five at most; anyone who can open the page can use it). `live stop` leaves the phone on.

- Connections come back by themselves: the page redials when the network or the server was gone, the terminal and Gemini too. Back within two
  minutes, the conversation goes on; later it starts anew.
- Gemini is connected only while the microphone of a `/live` page, or a call in live mode, is connected.
- While live is on, answers to `[Call …]` jobs are told by the live model only. Other answers are read aloud by the hook in `term/claude` only while `/term` (or `/`) is connected with a microphone or during a phone call,
  on Walkie Speaker; otherwise it stays quiet (`~/.claude/tts-off` and `tts-no-autotap`, marked `genie-live`, are created and removed again).
- Jobs are typed into the pane as `[Call 12:34:56] …`. The answer is read from the session files of the program in the pane. Those of Claude Code (`~/.claude`) are not a
  documented interface; without its status file, the visible screen tells whether it is working.
- By default a job goes to `ask_quick`; only what needs this computer or the conversation so far goes to the pane. Each one starts a new worker (Pi or Claude Code, the same as in the pane;
  `PARALLEL_HARNESS=pi` or `claude` fixes it, see [parallel-assistant](../parallel-assistant)), up to five at once, so they don't wait for a long job. Each one opens in a floating pane (`PARALLEL_SHOW=team` or
  `background` to change it, also for agents that the pane starts). They can only search the web (no commands,
  no files, no MCP) and don't know the conversation; what they can't do goes to the pane.
  Gemini speaks a short version; the full answer, with sources, is shown in the pane when it is free, and kept in `~/.local/share/parallel-assistant/`. With Pi a plain answer took 1 s, a web search 4 to 6 s.
- A result is told when neither side is speaking, and again if it got lost because you interrupted.

How Gemini talks and what it hands over is written in [`prompt.md`](prompt.md). It is read again for every new conversation: edit it, then reconnect.
What the program in the pane should know about a call is `NOTE` in `harness.py` (and `EXTRA` in `claude_code.py` and `pi.py`). It is added once, to the first job of a conversation, and
again when a browser comes back after more than two minutes, and when the pane starts a new conversation (`/clear` in Claude Code, `/new` in Pi).
Every other job gets the one-line `BRIEF` (in the same files).
The tools and the limits on phone calls are in `live.py`.

### Live tools

Handing a job to the pane takes about half a minute (373 jobs in `live.log`: median 28 s; logins 88 s, playback 53 s), almost all of it the agent thinking.
The live tools skip the pane: Gemini calls them and they run a command right away.
[`live_tools.py`](live_tools.py) only manages: it finds the shortcuts, describes them to Gemini, asks first when needed, runs them and logs. The work itself is in the executables of `~/.config/talk-to-genie/shortcuts/` (`GENIE_SHORTCUTS`), also `media`, `login`, `show` and `android`, which are not part of this repository.
A shortcut with `# genie-arg: name[!] type what` lines (`!` required; type `text`, `number`, `yes` or `a|b|c`) is a tool of its own; one without is run through `shortcut`. Exit code 4 means: ask the user first. Each call is logged with its time (`grep "live tool" live.log`).

| tool | does | with | time (2026-12-19) |
|---|---|---|---|
| `media` | pause, resume, stop, next, volume, mute; "play X" finds X on YouTube and plays it in a floating pane; "play the playlist X" plays it video after video, then the next playlists found (next/previous video or list) | MPRIS over `busctl`, `wpctl`, `yt-dlp`, `vidcat` | volume 0.02 s, YouTube search 2.2 s |
| `login` | is this site logged in, log in again | the `auto-login` skill (`--no-person`) | 5 s when Chrome is not connected, instead of 35 s |
| `shortcut` | runs any other script of that folder | your scripts | as fast as the script |
| `show` | opens a picture, document, video or page in a floating pane, closes it, turns pages | the `tmux` skill | close 0.35 s |
| `android` | opens an app of [Waydroid](https://waydro.id), reads the screen, taps by text, back, home, scroll, types | `sudo -n waydroid shell` | tap or key 0.2 s, reading the screen 2.2 s, open 4 s |

- A shortcut is an executable file with `# genie: what it does` near the top; add `# genie-confirm: yes` when it pays, sends, books or deletes. Only these files run,
  the argument is passed as one argument (no shell), and Gemini sees the list when it connects. Good ones are `bsk recipe` replays of a site flow you do often.
- `android` needs Waydroid running in a Wayland session (it starts it if there is a `wayland-N` socket) and `sudo` without a password for `waydroid shell`. It sets `EXTERNAL_STORAGE`,
  without which `uiautomator` dies at once. It opens apps with `am start` (with `monkey` they stayed behind Smart Dock). Korean text cannot be typed yet.
  Apps that check for root refuse to run in a rooted Waydroid (Magisk): Korail+ did.
- The code refuses, without `confirmed`, a button like 결제, 예매하기, 예약하기, 발권, 보내기, 삭제, and a shortcut marked `genie-confirm`; Gemini is told to ask you first. Menus like "승차권 예매" are not refused.

Settings (`GENIE_LIVE_…`): `MODEL` (the full API name, default `gemini-4-live`; see below), `VOICE` (`Kore`), `PROMPT` (another prompt file), `MIC_SINK`, `SPEAKER`, `STOP` (`0`: no stop words).

The stop words (`stopword.py`) are recognized on this computer by a small Korean model (sherpa-onnx, about 130 MB, downloaded once to `~/.cache/talk-to-genie/stopword`), because Gemini neither hears nor
transcribes you while it speaks. Only the word by itself counts ("멈추지 마" does not). It does not work over the phone (8 kHz), or with Qwen.
`live.log` tells, for every time Genie speaks, what was heard, whether it was a stop word, how loud the microphone was and how long it took (`grep "stop words" live.log`). A stop also shows in the
status line of tmux for 4 s, and is added to the next job, so the program in the pane has it in its conversation.

### Pi, or another harness

The pane may also run [Pi](https://github.com/earendil-works/pi): start `pi` in a tmux pane and run `talk-to-genie live start <that pane>`, or quit Claude Code and start Pi in the
same pane while live is on. Live sees which one is running. `ask_quick` keeps its own workers; the agent mode in the note is only for Claude Code, and Pi reads the files of the two
skills when a job needs them.

`harness.py` does everything they share (typing a job, waiting, finding the answer, the note). A harness is one small file that says how it differs:

| | [`claude_code.py`](claude_code.py) | [`pi.py`](pi.py) |
|---|---|---|
| `command`: what tmux calls it | `claude` | `pi` |
| `working()` | status file in `~/.claude/sessions`, else the screen | the line above the input box (`BUSY`) |
| `session()`, `records()` | `~/.claude/projects/*/ID.jsonl` | `~/.pi/agent/sessions/*/*.jsonl` |
| `fresh()`: a new conversation that has no file yet | not needed | after `/new`, the line below the input box shows no tokens |
| a job typed while it works (`ENTER`) | `Enter`: Claude Code decides when to look at it | `M-Enter`: after the work at hand |
| agent mode (float, team …) | the `tmux` skill (`/tmux`) | none |
| `said()`: its words in one record | `text`, `tool_use` | `text`, `toolCall` |

To add one, write such a file and put it in `kinds()` in `harness.py`. `python3 harness.py PANE` tells what runs in a pane, `python3 test_harness.py` checks
the reading of records, and `python3 test_harness.py PANE` gives the harness in that pane a real job.

### Qwen instead of Gemini

```bash
GENIE_LIVE_MODEL=qwen-audio-3.1-realtime-plus talk-to-genie live   # answers when you stop talking; Korean speech and transcript
GENIE_LIVE_MODEL=qwen-audio-3.1-live talk-to-genie live            # listens while it speaks
```

Needs `DASHSCOPE_API_KEY` and `WORKSPACE_ID` (Alibaba Cloud Model Studio), looked up like the Gemini key. `QWEN_LIVE_REGION` is the region of the key
(`cn-beijing`, or `ap-southeast-1` for Singapore), `QWEN_LIVE_LANGUAGE` the language of realtime-plus (`ko`), `QWEN_LIVE_SESSION_MODEL` the model that talks in `qwen-audio-3.1-live`
(`session.model`, `qwen-audio-4.0-realtime-preview`). Your voice then goes to Alibaba Cloud.

In our short tests `qwen-audio-3.1-live` left the Korean transcript mostly empty, and once said it would hand over a job without doing it.
With auto-call-assistant it never hung up by itself, so no summary was written: keep Gemini for that. The code is in [`qwen_live.py`](../qwen_live.py).

## Privacy and safety

- Your voice, the agent's answers and the terminal screen (when asked about) go to Google. **On the free tier Google may use them to improve its
  products**; use a paid key for anything private.
- Whoever can open the page or call the number can give the agent in the pane work, with the permissions that pane has. There is no login.
- Gemini is told to ask back before deleting, sending, paying or publishing. That is an instruction to a model, not a lock.
- `list_jobs` tells which jobs are being done and for how long; `cancel_job` cancels the ones you pick ("stop the news search"). A job that runs alone in the pane is stopped with Escape.
  If the program in the pane is doing something else too, it is told to drop only that job, which takes until its current command ends. Nothing is undone.
- `call_phone` rings a number allowed in talk-to-genie phone ("call me on 1234"). Who answers joins the conversation in live mode, and talks to Claude Code in the pane in walkie-talkie mode. The limits are in code, not only in the prompt: allowed numbers
  only, not before Gemini asked and you spoke after that, 60 s between calls, 5 an hour. Gemini gets the last four digits, never the whole number.
  Whoever answers joins the conversation and can give the agent work too.
- The conversation is saved as text in `live.log` (readable only by you, not in git).

## Test

Talks to the real Gemini and to a Claude Code pane you give it, on temporary virtual devices (about 2 minutes):

```bash
uv run --script test_live.py <tmux pane with Claude Code>
uv run --script test_jobs.py                # listing and cancelling jobs, with fakes
uv run --script test_live_tools.py          # the live tools and their limits, with fakes; touches nothing
uv run --script test_call_phone.py [model]   # the call rules; never places a call
```
