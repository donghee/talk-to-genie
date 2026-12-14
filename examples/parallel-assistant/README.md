# parallel-assistant

An experiment: hand over **several lookups at once**. Each one gets its own new worker, [Pi](https://github.com/earendil-works/pi) or Claude Code, whichever called it, up to five at a
time, and the answers come back as one report. [`talk-to-genie live`](../live) uses the same code for `ask_quick`, so light questions on a call
don't wait for a long job.

```bash
./parallel-assistant "파이썬 최신 버전을 찾아 줘" "TCP 와 UDP 의 차이를 설명해 줘"
./parallel-assistant --dir ~/src/myproject "이 프로젝트가 무엇인지 설명해 줘" "설정 파일이 어디 있는지 찾아 줘"
```

The report goes to `~/.local/share/parallel-assistant/` (`PARALLEL_DIR`), readable only by you. It exits 1 if any task was not done.

The worker follows the caller: the program running in the tmux pane, looked up for every task. Outside tmux, Claude Code is known by `CLAUDECODE`; anything unknown gets Pi.
`PARALLEL_HARNESS` fixes it instead.

| `PARALLEL_HARNESS` | `pi` | `claude` |
|---|---|---|
| started as | `pi -p`; the answer is its output | `claude --bg`; the answer is read from Claude Code's session files, which are not a documented interface |
| models: `PARALLEL_MODEL`, `PARALLEL_COMPLEX_MODEL` | `deepseek/deepseek-flash`, `deepseek/deepseek-v4-pro` | `haiku`, `opus` |
| web | `web_search`, `web_fetch` from [`lookup.ts`](lookup.ts) | `WebSearch`, `WebFetch` |
| `--dir` | `read`, `grep`, `find`, `ls` | `Read`, `Grep`, `Glob` |
| watching it | a tmux pane each: what it thinks, searches, opens and answers, as it comes | a tmux pane each: the session itself, where you can also type; `claude agents` |
| paid by | the API key of the model's provider | your Claude subscription, not `ANTHROPIC_API_KEY` |
| needs | Chrome connected to `bsk` (browser-skill) for searches | a folder that you have trusted in Claude Code |

The panes float and close by themselves when the work is done; `PARALLEL_SHOW=team` puts them side by side, `background` opens none. They come from the `tmux` skill (`~/.claude/skills/tmux`, or [`skills/tmux`](../../skills/tmux) here if it is not installed).

The smaller model sees every task first. Searches, facts, summaries and short explanations it answers itself; design, root causes and judgment across many sources it
passes on to the bigger one.

- What a model wrote is read by code (`parse`): a missing or decorated marker doesn't lose the answer, the spoken version is stripped of addresses and lists and cut to
  three sentences, and a task without an answer is tried once more with the bigger model.
- They can only read the folder given with `--dir` (nothing without it) and search the web: no commands, no edits, no MCP servers, not `.env` files.
  So they can't get in each other's way. Work that needs more is reported as not done; give it to your main harness.
- Pi has no web tools and does not keep its tools inside a folder, so `lookup.ts` does both. A search opens DuckDuckGo in your Chrome through `bsk` and closes it again.
  A page is read without your logins and only at public addresses: a page that tries to give orders can't use your accounts or your home network. Pages that need
  JavaScript or a login can't be read; give those to your main harness.
- They don't know your conversation. Write each task so that it can be understood alone.
- With Pi a plain answer took 1 s and a web search 4 to 6 s; with Claude 4 to 6 s and about 12 s.

`parallel.py` is what they share (the rules, passing on, reading the answer, the report), [`workers.py`](workers.py) has one class per harness: `run` does a task, `done`
cleans up. To add one, write such a class and put it in `KINDS`. `python3 test_parallel.py` checks everything without a model.
