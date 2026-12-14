#!/usr/bin/env bash
# pane-run.sh — run one shell command per tmux pane so progress stays visible.
#
# Usage: printf 'LABEL\tCOMMAND\n' ... | pane-run.sh -d WORKDIR [opts]
#        pane-run.sh -d WORKDIR tasks.txt
#
# One task per line, "COMMAND" or "LABEL<TAB>COMMAND" (the label shows in the
# pane border so a grid stays readable). Blank and #comment lines are skipped.
#
# Panes land in the CURRENT window unless -w names another: the point is that
# the user sees the fan-out without navigating anywhere, so this script never
# creates a window or a session of its own.
#
# Opts: -w WINDOW  target window        -S  split panes, not floating popups
#       -l LAYOUT  split layout         -k  hold panes open until Enter
#       -t SECS    tail sleep (3)       -B  no border labels
#       -s WxH     min readable pane size, for the budget warning
#       -K         keep the inherited ANTHROPIC_API_KEY (default: blanked)
#
# Panes inherit tmux's SERVER environment, captured when the server started --
# not the caller's shell. A stale ANTHROPIC_API_KEY there takes precedence over
# the claude.ai login and silently disables org connectors in every pane, even
# when the calling shell has no key. So each pane command runs with
# ANTHROPIC_API_KEY set to the empty string; pass -K if a task genuinely needs
# the key (an SDK script, a curl to the API).
#
# State in WORKDIR/.panes/: log_N.txt, done_N (exit code, written last),
# panes.tsv (id/label/command), total.
set -uo pipefail

WORK=""; WIN=""; KEEP=0; TAIL=3; LAYOUT=tiled; BORDERS=1; MINW=40; MINH=10; FLOAT=1
KEEPKEY=0
while getopts "d:w:l:kt:Bs:SKh" o; do case "$o" in
  d) WORK=$OPTARG ;;   w) WIN=$OPTARG ;;    l) LAYOUT=$OPTARG ;;
  k) KEEP=1 ;;         t) TAIL=$OPTARG ;;   B) BORDERS=0 ;;
  S) FLOAT=0 ;;        s) MINW=${OPTARG%%x*}; MINH=${OPTARG##*x} ;;
  K) KEEPKEY=1 ;;
  h) awk 'NR>1 && /^#/ {sub(/^# ?/,""); print; next} NR>1 {exit}' "$0"; exit 0 ;;
  *) exit 2 ;;
esac; done
shift $((OPTIND - 1))

die() { echo "pane-run: $1" >&2; exit "${2:-2}"; }

# $TMUX is unset in some agent/job shells even when the server is reachable,
# so ask tmux itself instead of refusing outright.
tmux display-message -p '#{session_name}' >/dev/null 2>&1 || die "no reachable tmux server" 1
[ -n "$WORK" ] || die "-d WORKDIR is required"

# tmux >= 3.7 has new-pane, which does NOT split: it pops the pane up floating
# even when -h/-v is passed, and select-layout would swallow those popups back
# into the layout. So splits always go through split-window, and the re-tiling
# below is skipped on the floating path.
if [ "$FLOAT" -eq 1 ] && tmux list-commands | grep -q '^new-pane'; then NP=new-pane
else FLOAT=0; NP=split-window; fi
# Default target is the window we were invoked from — never a new one. Anchor
# to $TMUX_PANE (our own pane) rather than the globally active window: with an
# earlier fan-out's floating panes still alive, "active" can resolve to one of
# those popups and the batch lands where the user is not looking. An empty -t
# falls back to the active window. Batches should still capture the resolved
# window once and pass it back with -w.
[ -n "$WIN" ] || WIN=$(tmux display-message -p -t "${TMUX_PANE:-}" '#{session_name}:#{window_index}')

mkdir -p "$WORK" || exit 1
STATE="$WORK/.panes"; rm -rf "$STATE"; mkdir -p "$STATE"

# Read every task up front so the pane budget can be checked before splitting.
tasks=()
while IFS= read -r line; do
  case "$line" in ''|\#*) continue ;; esac
  tasks+=("$line")
done < "${1:-/dev/stdin}"
N=${#tasks[@]}
[ "$N" -gt 0 ] || die "no commands on input"

# How many panes stay readable here? tmux tiles rather than overlaps, so the
# failure mode is panes shrinking past legibility (and eventually "no space for
# new pane"). Budget = grid cells of MINW x MINH, each losing a row to its
# border title.
read -r WW WH <<<"$(tmux display-message -t "$WIN" -p '#{window_width} #{window_height}')"
cols=$(( WW / (MINW + 1) )); rows=$(( WH / (MINH + BORDERS + 1) ))
FIT=$(( (cols > 0 ? cols : 1) * (rows > 0 ? rows : 1) ))
if [ "$N" -gt "$FIT" ]; then
  echo "pane-run: WARNING $N tasks but window $WIN (${WW}x${WH}) fits ~$FIT readable panes." >&2
  echo "pane-run:   -> batch $FIT at a time into this same window (-w $WIN), or use fewer," >&2
  echo "pane-run:      better-scoped tasks. Do not park them in a new window." >&2
fi

if [ "$BORDERS" -eq 1 ]; then
  tmux set-window-option -t "$WIN" pane-border-status top >/dev/null 2>&1
  tmux set-window-option -t "$WIN" pane-border-format \
    ' #{pane_index} #{pane_title} #{?pane_dead,[dead],#{pane_current_command}} ' >/dev/null 2>&1
fi

for i in "${!tasks[@]}"; do
  n=$((i + 1)); line=${tasks[$i]}
  if [[ $line == *$'\t'* ]]; then label=${line%%$'\t'*}; cmd=${line#*$'\t'}
  else label="task $n"; cmd=$line; fi
  log="$STATE/log_$n.txt"; marker="$STATE/done_$n"

  # tmux runs this under default-shell (often plain sh), so no bashisms below.
  # ( cmd ) subshell: an `exit` inside the task must not kill the pane before
  # the marker is written. The rc is stashed from inside the pipeline and only
  # renamed to done_N once tee has finished, so a poller never sees the marker
  # while output is still flushing.
  # The banner prints $cmd inside single quotes, so a quote in the command
  # itself would end that string and break the whole pane command.
  esc=${cmd//\'/\'\\\'\'}
  # Blank the server-inherited key so the pane uses the claude.ai login and
  # loads connectors. Exported empty, not unset: -K is the escape hatch.
  if [ "$KEEPKEY" -eq 1 ]; then envpre=""
  else envpre="ANTHROPIC_API_KEY=''; export ANTHROPIC_API_KEY; "; fi
  inner="${envpre}echo '--- [$n] $esc'; { ( $cmd ) 2>&1; echo \$? > '$marker.rc'; } | tee '$log'; \
echo \"--- [$n] exit=\$(cat '$marker.rc' 2>/dev/null || echo 1)\"; mv '$marker.rc' '$marker'"
  # -k holds the pane open from inside the command; setting remain-on-exit
  # afterwards would race a fast task to the finish.
  if [ "$KEEP" -eq 1 ]; then
    inner="$inner; echo '--- [$n] press Enter to close ---'; read -r _ || sleep 86400"
  else
    inner="$inner; sleep $TAIL"
  fi

  # No size flags: panes come up at tmux's default size.
  id=$(tmux $NP -t "$WIN" -d -P -F '#{pane_id}' -c "$WORK" "$inner" 2>&1)
  case "$id" in
    %*) ;;
    *)  echo "pane-run: failed to create pane for task $n ($label): $id" >&2
        echo 1 > "$marker"; continue ;;
  esac
  tmux select-pane -t "$id" -T "$label" >/dev/null 2>&1
  printf '%s\t%s\t%s\n' "$id" "$label" "$cmd" >> "$STATE/panes.tsv"
  # Re-tile after every split, or tmux keeps halving the last pane: sizes go
  # lopsided and later splits fail for lack of space.
  [ "$FLOAT" -eq 1 ] || tmux select-layout -t "$WIN" "$LAYOUT" >/dev/null 2>&1
done

echo "$N" > "$STATE/total"
[ "$FLOAT" -eq 1 ] && kind=floating || kind="split ($LAYOUT)"
echo "pane-run: launched $N $kind pane(s) in window $WIN (~$FIT fit readable)"
echo "  state: $STATE"
echo "  poll:  ls $STATE | grep -c '^done_'   # of $N"
echo "  logs:  $STATE/log_N.txt   (exit code in $STATE/done_N)"
[ "$KEEPKEY" -eq 1 ] && echo "  auth:  ANTHROPIC_API_KEY inherited from the tmux server (-K)" \
                     || echo "  auth:  ANTHROPIC_API_KEY blanked in panes (claude.ai login + connectors)"
[ "$KEEP" -eq 1 ] && echo "  cleanup: cut -f1 $STATE/panes.tsv | xargs -rn1 tmux kill-pane -t"
[ "$BORDERS" -eq 1 ] && echo "  borders: tmux set-window-option -t $WIN -u pane-border-status   # to undo"
exit 0
