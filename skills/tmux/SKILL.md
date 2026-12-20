---
name: tmux
description: "tmux panes for what the user should see. (1) Show things in a floating pane: any file `preview` (picks the tool below by file type), pictures `imgcat`, documents (PDF, HWP, Office) `pdfcat`, videos and URLs `vidcat`, Chrome live `webcat`, any program `popup`. Use for \"터미널에 보여 줘\", \"떠 있는 칸에 띄워 줘\", \"그림/문서/영상 띄워 줘\", \"칸 닫아 줘\", and for builds, tests and fetches the user should see running. (2) Agent mode: switch where the agents of this conversation run and are shown (subagent panel, floating or split panes, background): `/tmux panel|float|team|background|view|last|stop|clean|status`, \"서브에이전트 패널로\", \"에이전트를 tmux 로 보여 줘\", \"팀메이트 모드처럼\", \"백그라운드로 돌려 줘\", \"에이전트 뷰 띄워 줘\". Once float, team or background was chosen in this conversation, also before starting any agent. Otherwise leave agents to Claude Code as it is."
argument-hint: panel | float (on) | team | background (off) | view | last [N] | stop [name] | clean | status
allowed-tools: Bash(~/.claude/skills/tmux/scripts/agent-mode:*)
license: Vibecoded
hooks:
  PostToolUse:
    - matcher: Bash
      hooks:
        - type: command
          command: ~/.claude/skills/tmux/scripts/agent-mode hook
  Stop:
    - hooks:
        - type: command
          command: ~/.claude/skills/tmux/scripts/agent-mode hook
---

# tmux

Requested: "$ARGUMENTS". Result (if it is a command to run, run it first):

!`~/.claude/skills/tmux/scripts/agent-mode switch "$0"`

If the request was `panel`, `float` (`on`), `team`, `background` (`off`), `view`, `last`, `stop`, `clean` or `status`: tell the user the result in one short line and stop.
If it was about showing something, go to "Showing things in a pane". Otherwise the rest is how to run agents.

## Showing things in a pane

The tools are in `~/.claude/skills/tmux/scripts/`; if they are on PATH, the name alone is enough. The viewers have the same shape: `X [open] WHAT`, `X close`, `X help`.
When unsure which one fits a file, use `preview`: it hands the file to the right viewer, and shows markdown, text and the like itself.
They return at once and open a floating pane that leaves the keys to the pane below.

| Tool | Shows | More |
|---|---|---|
| `preview` | any file: pictures → `imgcat`, documents → `pdfcat`, videos and URLs → `vidcat`; markdown (glow), text and code (bat), archive lists and audio info in a pager | `--page N`; `preview close` also closes those three |
| `imgcat` | pictures only (several on one sheet) | `--page N` |
| `pdfcat` | PDF, HWP, Word, Excel, PowerPoint, ODF | `next [N]`, `prev [N]`, `page [N\|first\|last]` |
| `vidcat` | videos and URLs, with sound; YouTube with Korean subtitles | `--start SEC`, `--mute`, `--no-subs` |
| `webcat` | the user's Chrome live, through bsk | `list`, `click N\|TEXT`, `scroll`, `back`, `--scope NAME` |
| `popup` | any program in a floating pane, one per name | `open NAME --title T -- COMMAND`, `toggle`, `close NAME`, `list` |

- Every viewer takes `--time SEC`: it closes by itself SEC seconds after it starts showing.
- Run them from your own pane. Pictures go to every attached terminal that can draw them (kitty, ghostty, a talk-to-genie term browser); exit 3 means there is none. Text and `popup` work in any terminal.
- `vidcat` on YouTube: the video's own Korean subtitles, else its original ones translated with `claude -p` (Sonnet; uses the user's plan; about 25 s for a 20-minute video, kept in `~/.cache/vidcat`). It prints which it used, or why there are none; tell the user.
- An open pane does not mean the user is looking at it.
- `webcat` leaves login and payment pages grey and slows bsk down: `webcat close` before delicate browser work.
- Close only what you opened: `popup close --all` also closes the panes of others, such as talk-to-genie's conversation.

`termpic.py` is what the viewers share. Browser terminals are recognized through the talk-to-genie folder, found by the `talk-to-genie` command or `GENIE_HOME`.

# Agent mode

`T=~/.claude/skills/tmux/scripts/agent-mode`

In `float`, `team` and `background`, agents run as Claude Code background sessions (`claude --bg`). A floating pane is only a window onto one (`claude attach`). So switching either way
never stops or restarts the work.

| Command | Effect |
|---|---|
| `$T panel` | Claude Code as it is, and how every conversation starts: Claude's own `Agent` tool, shown in the subagent panel below the prompt (`/tasks` lists finished ones). No rule from this skill. They end with the conversation. |
| `$T float` (`on`) | Background sessions, each in a floating tmux pane. The ones of this conversation working now get a pane too. |
| `$T team` | The same, side by side as in Claude Code's teammate mode: this pane on the left, the agents in split panes on the right. Floating when there is no room. |
| `$T background` (`off`) | Background sessions without panes. The user watches them with `claude agents`. |
| `$T view` | Opens Claude Code's agent view (`claude agents`, every background session) in a floating pane; again closes it. Works in every mode. |
| `$T last [N]` | Shows the last answer (or N) again, also those of lookups from a live call. |
| `$T stop [NAME]` | Stops the working agents started in this conversation, or only those with NAME in their name or id. |
| `$T clean` | Removes the finished agents started in this conversation from `claude agents`. The answers stay. |
| `$T status` | One line: the id of this tmux window, this conversation's open panes and working agents (`+N`: not from this conversation). The mode is what was last chosen in this conversation, else `panel`. |

The choice is stored nowhere: it holds because you keep to it in this conversation. Every new conversation is `panel`.

## The four modes

- **`panel`** (default): subagents of this conversation, in the panel below the prompt. They end with the conversation. Needs no tmux.
- **`float`**: background sessions in floating panes on top of this window. This pane keeps its size but is partly covered.
- **`team`**: the same sessions in split panes: this pane shrinks to the left, agents share the right 65% (below, in a window under 100 columns).
  Without room for 7 rows each, the next one floats. Only a way of showing them: they don't message each other, unlike Claude Code's own agent teams (`teammateMode`).
- **`background`**: the same sessions without panes. `claude agents` or `$T view` lists them.

Switching to `background` or `panel` closes the panes; the agents go on.

## Running agents

The mode is the last one the user chose in this conversation; don't change it yourself.

- **`panel`**, or none chosen: use the `Agent` tool the way you would without this skill. Nothing below applies.
- **`float`, `team`, `background`**: for any fan-out (parallel research, per-file review, independent verification, work-list processing) use `run MODE` below, not the
  `Agent` tool.

In those three modes, fall back to `Agent` only if background sessions can't be started, and say so when you do.

When running several tasks at once, use a cheaper model for the simple ones: `--model haiku` for lookups, searches, summaries, formatting and other
mechanical work. Keep the default model for design, debugging, code changes that need judgment, and final review. If a cheap model's result looks wrong
or incomplete, redo it with the default model.

```bash
A=$($T run float --model haiku --name "docs" -- "PROMPT 1")
B=$($T run float --name "bugs" -- "PROMPT 2")
$T wait $A $B          # with run_in_background: prints each answer, closes the panes; exit 1 if one gave no answer
```

- The mode comes first. Everything between it and `--` goes to `claude --bg`: `--model`, `--effort`, `--permission-mode`, `--allowedTools`, `--tools`, `--restricted`, `--append-system-prompt`.
- Start it in a folder that the user has already trusted in Claude Code, or it won't start ("Workspace not trusted"). Don't work around that; tell the user.
- An agent knows nothing of this conversation. Give it one thing to do, the paths it needs, the shape of the answer, and what not to do (read-only agents: `--tools`).
- Run at most about six at once: panes fill the window from the right, three high, two columns in a normal window. More than that overlap.
  If the user wants them overlapping ("겹치게", "모바일처럼"), put `AGENT_MODE_LAYOUT=stack` before `run`; windows under 100 columns always do that.
- `run` gives each agent a hook that reports its answer the moment it is done (so don't poll `claude agents` yourself, just `wait`). With your own `--settings` that
  hook is missing and `wait` notices the end some 10 s later.
- An agent that asks something back counts as finished: `wait` prints the question. Start a new one with the answer, or let the user type into it (`claude attach ID`).
- Finished agents stay listed in `claude agents`. `clean` removes the ones started here; leave the user's own alone.
- The hooks of this skill show every answer from `wait` to the user in this conversation, by code, and `~/.local/share/agent-mode/` keeps them. So don't repeat
  them: add only what the user needs on top (a comparison, what is wrong or missing). If this skill was not loaded as a skill, the hooks don't run: then show them yourself.
- "`claude agents` can't be read" means unknown, not "no agents": `wait` goes on (up to 10 minutes), the other commands change nothing. Also pass on lines like `not shown`, `not stopped`.
- Say plainly when an agent gave no answer. Read what it did with `claude logs ID`.

Without a tmux server, or with tmux older than 3.7, agents still run in the background; say that no panes could be shown.

## Commands that are not agents

For builds, tests or fetches that the user should see running, `scripts/pane-run.sh` runs one shell command per pane, whatever the mode:

```bash
printf 'api\tmake test-api\nweb\tmake test-web\n' | ~/.claude/skills/tmux/scripts/pane-run.sh -d "$WORK" -S
```

`-d` is a scratch folder, `-S` tiles the panes instead of floating them. Output and exit codes are in `$WORK/.panes/log_N.txt` and `done_N`. `pane-run.sh -h` lists the rest.
Close only panes you opened; never `tmux kill-pane -a`.
