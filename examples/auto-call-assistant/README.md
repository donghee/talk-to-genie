# auto-call-assistant

An experiment: ask Claude Code to **call someone and find something out**. An AI assistant (Gemini Live) makes the call, has the conversation in
Korean, hangs up, and leaves a report, the conversation as text and a recording. You can keep talking with Claude in the meantime.

```
auto_call.py ◀── ws ──▶ talk-to-genie phone relay ◀──▶ nginx ◀──▶ kat ◀──▶ the person's phone
     ▲
     └──▶ Gemini Live
```

The call does not use the virtual devices (Walkie Mic, Walkie Speaker). So it cannot mix with a running `talk-to-genie live` or with other sound, there is
nothing to create or clean up per call, and the person on the phone cannot reach Claude Code: the only tool of the assistant is hanging up.

## Use

Needs a working [talk-to-genie phone](../phone) (`talk-to-genie phone`) and `GEMINI_API_KEY` in `.env` in this folder (or at the top of the repository, or in the environment).

```bash
./auto-call-assistant 5678 "Ask how they feel today and whether anything hurts" --name 홍길동 --from 김철수
```

The number must be registered in talk-to-genie phone (`auth.py owner-add`, or the `/phone/options` page); the last four digits are enough.
It rings for 30 s, talks for 5 minutes at most, and hangs up after 15 s without a word. kat charges for outgoing calls.

Each call gets a folder in `~/.local/share/auto-call-assistant/` (`AUTO_CALL_DIR`), readable only by you:

- `report.md`: the result, a summary, and the conversation with times
- `call.wav`: the recording, the person on the left channel and the assistant on the right

How it talks is in [`prompt.md`](prompt.md). Other settings: `AUTO_CALL_VOICE`, `AUTO_CALL_MODEL`.

## Before you call someone

- It says at the start that it is an AI, for whom it calls, and that the call is recorded, and asks if that is fine. Keep that in the prompt.
- It does not promise, book or pay anything, and does not ask for passwords or account numbers.
- What is said goes to Google; on the free tier Google may use it. Tell people, or use a paid key.
- A registered number may also call in and then reaches Claude Code (see talk-to-genie phone). Register only people you trust with that.

## Test

A full conversation with a pretend person; real Gemini, no phone call:

```bash
uv run --script test_auto_call.py [folder for the result]
```
