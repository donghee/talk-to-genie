# talk-to-genie

**An experiment in using audio as the interface to a coding agent: [Claude Code](https://claude.com/claude-code) or [Pi](https://github.com/earendil-works/pi).**
It runs in a tmux pane on a Linux machine; you talk to it and hear its answers from somewhere else: a browser on your phone,
an ordinary phone call, or a live voice model that talks with you while the agent works.

All of these share one base, `talk-to-genie` itself: it turns a web browser into a **speaker and microphone for Linux** over WebRTC.
No app to install: open a page in Safari/Chrome on the same network and tap once. It works without an agent too, for any Linux program.

- Linux sees an output device **RTC-Speaker** and an input device **RTC-Mic** (PipeWire / PulseAudio virtual devices).
- Audio sent to RTC-Speaker plays in the browser; the browser's microphone comes out of RTC-Mic.
- Low latency on a local network (WebRTC/Opus), one tap to connect both directions.

## Examples

Each one tries a different way of talking to the agent. `live` and `parallel-assistant` work with both; the voice input and the spoken answers of `term` and `phone` need Claude Code:

- [`talk-to-genie term`](examples/term): puts the tmux terminal under the audio button, so one browser page is enough to talk to Claude Code and watch it work.
- [`talk-to-genie phone`](examples/phone): replaces the browser's audio with an ordinary phone call through a Korean 070 number, in both directions.
- [`talk-to-genie live`](examples/live): puts Gemini Live in front for a natural conversation you can interrupt, and hands the real work to Claude Code or Pi in tmux.
- [`auto-call-assistant`](examples/auto-call-assistant): phones someone for you, asks what you wanted to know, and leaves a report, the conversation as text and a recording.
- [`parallel-assistant`](examples/parallel-assistant): hands several lookups to several workers (Pi or Claude Code) at once and collects the answers.

For the agent, in Korean: [`AGENTS.md`](AGENTS.md) has the short rules, [`TOOLS.md`](TOOLS.md) says which tool to use for what, and what each example's model may use.
`AGENTS.md` is read by Claude Code and Pi started in this repository (Claude Code reads only `CLAUDE.md` if there is one), and given to the Pi workers of `parallel-assistant`.
For a Pi started in another folder, add it with `--append-system-prompt` or an extension of your own. `TOOLS.md` is read only when needed.

## Requirements

- Linux with PipeWire (or PulseAudio) and `pactl`, `parec`, `pacat`, `ffmpeg`, `openssl`
- [uv](https://docs.astral.sh/uv/) — dependencies (`aiortc`, `aiohttp`) are declared inline in `server.py` and installed automatically

## Usage

```bash
./talk-to-genie start    # turn on everything: the server, /term, phone and live (run it in the tmux pane of Claude Code or Pi)
./talk-to-genie server   # audio only: create RTC-Speaker / RTC-Mic and start the server (:8790 http, :8791 https)
./talk-to-genie all      # make RTC-Speaker / RTC-Mic the default output / input
./talk-to-genie local    # switch defaults back to the original devices
./talk-to-genie term     # /term: the page with a tmux terminal; / stays the plain page (stop: ./talk-to-genie term stop)
./talk-to-genie phone    # answer a 070 number and serve /phone (stop: ./talk-to-genie phone stop)
./talk-to-genie phone call <number>   # call an allowed number from the 070 number
./talk-to-genie live     # /live: talk with Gemini Live, Claude Code or Pi does the work (stop: ./talk-to-genie live stop)
./talk-to-genie test     # play a 2 s test tone on RTC-Speaker
./talk-to-genie status
./talk-to-genie stop     # stop everything (live, phone, the server with /term) and remove the virtual devices
```

Open `http://<linux-ip>:8790` in a browser and tap the circle to listen.

### Default devices: `all` and `local`

- `talk-to-genie all` makes **RTC-Speaker** the default output and **RTC-Mic** the default input, so every app (and new audio streams) uses the browser.
  The previous defaults are saved in `prev-default-sink` / `prev-default-source` next to the script. Running `all` again keeps the original devices; it never saves RTC itself.
- `talk-to-genie local` restores the saved output and input and deletes the saved files. `talk-to-genie stop` does the same before removing the virtual devices.
- PipeWire (WirePlumber) applies a default-device change a moment later, so the script waits (up to 2 s) until the new default is actually visible before reporting.
- Streams that are already playing stay on their current device; only new streams follow the default.
- If no browser is connected while `all` is active, Linux audio goes nowhere. Reconnect the page or run `talk-to-genie local`.

### Virtual devices

`talk-to-genie server` (which `start`, `term`, `phone` and `live` use too) creates three PipeWire/PulseAudio devices with `pactl load-module`:

| Name | Kind | Shown as | Role |
|---|---|---|---|
| `rtc_speaker` | null sink | RTC-Speaker | Output. Its monitor is streamed to the browser. |
| `rtc_mic_sink` | null sink | RTC-Mic-Sink | The browser's microphone is played into it. |
| `rtc_mic` | remap source of `rtc_mic_sink.monitor` | RTC-Mic | Input that apps record from. |

- They are not persistent: after a reboot or a PipeWire restart, run `talk-to-genie start` again (and `talk-to-genie all` if you want them as defaults).
- `talk-to-genie stop` restores the saved defaults and unloads the three modules.
- To remove them by hand:

  ```bash
  pactl list modules short | grep -E 'rtc_speaker|rtc_mic'   # module ids
  pactl unload-module <id>                                     # repeat for each
  ```

### Microphone (needs https)

Browsers only allow the microphone on https. Create a local certificate once:

```bash
./talk-to-genie cert     # local CA limited (name constraints) to this host's name/IP; the CA key is deleted right after signing
```

Then on the browser's device (iPhone example):

1. Open `http://<linux-ip>:8790/ca.crt` and install the profile.
2. iOS: Settings → General → VPN & Device Management → install; then Settings → General → About → Certificate Trust Settings → enable it.
3. Open `https://<linux-ip>:8791` and tap the circle — listening and mic start together.

## Using it from another program

`server.py` can be imported: `make_app(page)` returns the aiohttp app with the audio routes, `run(app)` serves it on the http/https ports.
`GENIE_SERVER=<file> talk-to-genie server` runs that file instead of `server.py`.

The pages in [`examples`](#examples) are built this way.

`talk-to-genie term` and `talk-to-genie phone` serve `/`, `/term`, `/phone` and `/live` from one server without a login: anyone who can reach the port can
type into the terminal. Put a password in front of it before you expose it through a reverse proxy.

## Notes

- Tap the circle once to start audio and the microphone.
- Restarting the server disconnects the page; reload and tap again.

## License

MIT — see [LICENSE](LICENSE).
