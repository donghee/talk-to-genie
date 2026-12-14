#!/bin/bash
# Claude Code Stop hook (simple): say Claude's last answer as 2-3 short spoken sentences,
# then start voice recording again in the same tmux pane (voice tap mode), so you can just keep talking.
#   off: touch ~/.claude/tts-off   ·   speak but don't restart recording: touch ~/.claude/tts-no-autotap
#   voice: EDGE_VOICE (edge-tts voice name)   ·   log: ~/.cache/claude-tts-simple.log
[ -n "$CLAUDE_TTS_CHILD" ] && exit 0                  # the summary's own claude -p must not run this again
# is a browser (/term, /) or a call connected to Walkie Mic? Then speak on Walkie Speaker
# not if /live connected later: the user is talking there, and recording here too would take every word twice
walkie_on(){ pactl list short sinks 2>/dev/null | awk '$2 == "walkie_mic_sink" {print "w", $1} $2 == "live_mic" {print "l", $1}' | { cat; pactl list short sink-inputs 2>/dev/null; } |
  awk '$1 == "w" {w = $2; next} $1 == "l" {l = $2; next} $2 == w && $1 + 0 > a {a = $1 + 0} $2 == l && $1 + 0 > b {b = $1 + 0} END {exit !(a > b)}'; }
# is it switched off? A file made by talk-to-genie live (genie-live) does not count while /term is connected
off(){ [ -f "$1" ] && ! { grep -qsx genie-live "$1" && walkie_on; }; }
# the last thing the user said. The answer to a [Call …] job is told by the live model, not here
last_prompt(){ jq -rn 'last(inputs | if .type == "user" then .message.content elif .attachment.type? == "queued_command" then .attachment.prompt else empty end
    | if type == "array" then (map(select(.type == "text").text) | join(" ")) else . end | strings | select(. != "" and (startswith("<task-notification>") | not))) // ""' "$1" 2>/dev/null; }
off ~/.claude/tts-off && exit 0
DIR=$(cd "$(dirname "$(readlink -f "$0")")" && pwd)
EVENT=$(cat); LAST=$(jq -r '.last_assistant_message // empty' <<< "$EVENT"); TRANSCRIPT=$(jq -r '.transcript_path // empty' <<< "$EVENT")
[ -z "$LAST" ] && exit 0
[ -f "$TRANSCRIPT" ] && [[ "$(last_prompt "$TRANSCRIPT")" == *"[Call "[0-9][0-9]:* ]] && exit 0
umask 077; mkdir -p ~/.cache   # the log holds answer text: keep it private, not in /tmp
LOG=~/.cache/claude-tts-simple.log; CUR=~/.cache/claude-tts-simple.pid

(
  SPEECH=$(CLAUDE_TTS_CHILD=1 timeout 60 claude -p --model haiku --setting-sources "" --strict-mcp-config \
    --mcp-config '{"mcpServers":{}}' --disable-slash-commands --tools "" --no-session-persistence \
    "Rewrite the answer below as 2-3 short sentences to be spoken aloud, in the language it is written in.
Conclusion first. Don't read code, paths, URLs, tables or symbols. If it ends with a question for the user, end with that question.
Output only the sentences.

$LAST" 2>>"$LOG")
  [ -z "$SPEECH" ] && { echo "$(date) empty summary" >> "$LOG"; exit 0; }
  echo "$(date) $SPEECH" >> "$LOG"
  # a newer answer replaces the one being read
  [ -f "$CUR" ] && kill -- "-$(cat "$CUR")" 2>/dev/null
  setsid bash -c 'uv run -q --script "$1" "$2" | mpv --no-video --really-quiet --cache=no ${3:+"$3"} -' _ "$DIR/edge_speak.py" "$SPEECH" "$(walkie_on && echo --audio-device=pulse/walkie_speaker)" &
  echo $! > "$CUR"; wait $!
  [ "$(cat "$CUR" 2>/dev/null)" = "$!" ] || exit 0  # cut off by a newer answer: don't start recording
  rm -f "$CUR"
  off ~/.claude/tts-no-autotap && exit 0
  [ -n "$TMUX_PANE" ] || exit 0
  jq -e '.voice.enabled == true and .voice.mode == "tap"' ~/.claude/settings.json >/dev/null 2>&1 || exit 0
  "$DIR/claude-voice-tap" on "$TMUX_PANE" >>"$LOG" 2>&1
) </dev/null >/dev/null 2>&1 &
disown
exit 0
