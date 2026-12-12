# talk-to-genie live

An experiment: **talk naturally, let Claude Code or Pi do the work.** [Gemini Live](https://ai.google.dev/gemini-api/docs/live) is in front and
holds the conversation; it listens while it speaks, and you can interrupt it. When something needs the computer, it hands the job to
Claude Code or Pi in a tmux pane, keeps talking with you meanwhile, and tells you the result.

```
browser (WebRTC) or phone call ──▶ RTC-Mic ──▶ live.py ◀──▶ Gemini Live
             ▲                                  │   │ ask_claude · ask_quick · read_terminal · press_key · call_phone
             └───────── RTC-Speaker ◀───────────┘   ▼
                                                 tmux pane: Claude Code or Pi
```

The audio path is the same as in [talk-to-genie term](../term) (WebRTC) and [talk-to-genie phone](../phone); only the listener changes.

## Use

Needs what talk-to-genie term needs, plus `GEMINI_API_KEY`, looked up in this order: `.env` in this folder, `.env` at the top of the repository, the environment
(`chmod 600 .env`; git ignores it).

```bash
talk-to-genie live            # in the Claude Code or Pi pane (or: talk-to-genie live start <tmux target>); prints the address
talk-to-genie live status
talk-to-genie live log        # follow the conversation as text
talk-to-genie live stop       # back to Claude Code's own voice input
```

Open `/live` over https, tap the circle, and talk. It is the `/term` page with another hint, which also says when live is off.
`talk-to-genie live` also turns on talk-to-genie phone if it is set up, so a call to that number reaches Gemini too.
  `/live/phone` has the call link and a field to register a number (Korean numbers, five at most; anyone who can open the page can use it). `live stop` leaves the phone on.

- Connections come back by themselves: the page redials when the network or the server was gone, the terminal and Gemini too. Back within two
  minutes, the conversation goes on; later it starts anew. A dropped phone call has to be called again.
- Gemini is connected only while a browser microphone or a call is connected.
- While live is on, Claude Code's own recording is not started and its answers are not read aloud (`~/.claude/tts-off` and
  `tts-no-autotap`, used by the hook in `term/claude`, are created and removed again), so nothing is heard or said twice.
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
again for every new phone call, when a browser comes back after more than two minutes, and when the pane starts a new conversation (`/clear` in Claude Code, `/new` in Pi).
Every other job gets the one-line `BRIEF` (in the same files).
The tools and the limits on phone calls are in `live.py`.

Settings (`GENIE_LIVE_…`): `MODEL` (the full API name, default `gemini-4-live`; see below), `VOICE` (`Kore`), `PROMPT` (another prompt file), `MIC_SINK`, `SPEAKER`.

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
| agent mode (float, team …) | the `agent-mode` skill | none |
| `said()`: its words in one record | `text`, `tool_use` | `text`, `toolCall` |

To add one, write such a file and put it in `kinds()` in `harness.py`. `python3 harness.py PANE` tells what runs in a pane, `python3 test_harness.py` checks
the reading of records, and `python3 test_harness.py PANE` gives the harness in that pane a real job.

### Qwen instead of Gemini

```bash
GENIE_LIVE_MODEL=qwen-audio-3.1-realtime-plus talk-to-genie live   # answers when you stop talking; Korean speech and transcript
GENIE_LIVE_MODEL=qwen-audio-3.1-live talk-to-genie live            # listens while it speaks
```

Needs `DASHSCOPE_API_KEY` and `WORKSPACE_ID` (Alibaba Cloud Model Studio), looked up like the Gemini key. `QWEN_LIVE_REGION` is the region of the key
(`cn-beijing`, or `ap-southeast-1` for Singapore), `QWEN_LIVE_LANGUAGE` the language of realtime-plus (`ko`). Your voice then goes to Alibaba Cloud.

In our short tests `qwen-audio-3.1-live` left the Korean transcript mostly empty, and once said it would hand over a job without doing it.
With auto-call-assistant it never hung up by itself, so no summary was written: keep Gemini for that. The code is in [`qwen_live.py`](../qwen_live.py).

## Privacy and safety

- Your voice, the agent's answers and the terminal screen (when asked about) go to Google. **On the free tier Google may use them to improve its
  products**; use a paid key for anything private.
- Whoever can open the page or call the number can give the agent in the pane work, with the permissions that pane has. There is no login.
- Gemini is told to ask back before deleting, sending, paying or publishing. That is an instruction to a model, not a lock.
- `call_phone` rings a number allowed in talk-to-genie phone ("call me on 1234"). The limits are in code, not only in the prompt: allowed numbers
  only, not before Gemini asked and you spoke after that, 60 s between calls, 5 an hour. Gemini gets the last four digits, never the whole number.
  Whoever answers joins the conversation and can give the agent work too.
- The conversation is saved as text in `live.log` (readable only by you, not in git).

## Test

Talks to the real Gemini and to a Claude Code pane you give it, on temporary virtual devices (about 2 minutes):

```bash
uv run --script test_live.py <tmux pane with Claude Code>
uv run --script test_call_phone.py [model]   # the call rules; never places a call
```
