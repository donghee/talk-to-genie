#!/usr/bin/env python3
"""popup: one way to open floating tmux panes, so they look alike and do not cover each other. Needs tmux 3.7 or later

  popup open NAME [options] [-- COMMAND ...]     open it and return at once (prints the pane id). One popup per NAME: the old one is closed
  popup toggle NAME [options] [-- COMMAND ...]   close it if it is open, otherwise open it
  popup close NAME ... | --all
  popup list
  popup fit                                      put the popups of this window back to their size and place

A popup takes the first free corner, has its title in the border (with the mouse: [x] closes it), leaves the keys to the pane below, and is
fitted again when the window changes size. The lowest 8 lines of the window stay free for the prompt (POPUP_KEEP=N: another number). On a small screen, such as a phone, it spans the top with --small lines.
preview, imgcat, vidcat, pdfcat, webcat and talk-to-genie live show open their panes with this file too.
"""
import argparse, contextlib, fcntl, os, shlex, subprocess, sys

SMALL_W, SMALL_H = 100, 30      # 이보다 좁거나 낮으면 작은 화면으로 본다
try: KEEP = max(0, int(os.environ.get("POPUP_KEEP", "8")))      # 창 아래쪽에서 비워 둘 줄 수. 프롬프트 입력창과 상태 줄이 있는 곳
except ValueError: KEEP = 8
HOOK = "window-resized[77]"
BORDER = " #[bold]#{pane_title}#[default] #{?#{mouse},#[align=right]#[range=control|9][x]#[norange],}"


def tmux(*a): return subprocess.run(["tmux", *a], capture_output=True, text=True, errors="replace", stdin=subprocess.DEVNULL).stdout.strip()


def die(why, code=1): print("popup: " + why, file=sys.stderr); sys.exit(code)


@contextlib.contextmanager
def alone():
    """둘이 동시에 띄워도 같은 자리를 고르지 않게 한 번에 하나씩."""
    with open(os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/tmp", "popup-%d.lock" % os.getuid()), "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX); yield


def popups(where=("-a",)):
    """[(칸 번호, 이름, 크기 규칙)], 띄운 차례로"""
    out = [l.split("|", 2) for l in tmux("list-panes", *where, "-F", "#{pane_id}|#{@popup}|#{@popup_size}").splitlines()]
    return sorted((x for x in out if len(x) == 3 and x[1]), key=lambda x: int(x[0][1:]))


def free_spot(used, W, H, cols, rows, left=False, top=1, stack=False):
    """있는 칸들과 겹치지 않는 첫 자리 (x, y). 안쪽이 cols x rows 인 칸을 놓는다. used: 떠 있는 칸들의 안쪽 [왼쪽, 위, 너비, 높이].
    오른쪽 위, 왼쪽 위, 오른쪽 아래, 왼쪽 아래, 그다음은 있는 칸의 왼쪽과 바로 아래. stack: 바로 아래부터 본다. 없으면 None."""
    r, b = max(0, W - cols - 3), max(0, H - rows - 3); l = min(1, r); spots = [(l, top), (r, top)] if left else [(r, top), (l, top)]
    below = [(x, u[1] + u[3] + 1) for u in used for x in (r, l)]; spots += [*(below if stack else []), (r, b), (l, b), *[(u[0] - cols - 4, top) for u in used], *below]
    free = lambda p: p[0] >= 0 and p[1] + rows + 2 <= H and all(p[0] + cols + 2 < u[0] or u[0] + u[2] < p[0] or p[1] + rows + 2 < u[1] or u[1] + u[3] < p[1] for u in used)
    return next(filter(free, spots), None)


def floats(target, but=()):
    """그 창에 떠 있는 칸들의 자리. 이 도구로 띄우지 않은 것도 넣는다."""
    return [list(map(int, f[1:])) for l in tmux("list-panes", "-t", target, "-f", "#{==:#{pane_floating_flag},1}", "-F", "#{pane_id} #{pane_left} #{pane_top} #{pane_width} #{pane_height}").splitlines()
            if len(f := l.split()) == 5 and f[0] not in but]


def window(target):
    size = tmux("display-message", "-p", "-t", target, "#{window_width} #{window_height}").split()
    return tuple(map(int, size)) if len(size) == 2 else die("not inside tmux" if not target else "no such tmux pane: " + target)


def above_prompt(H): return H - min(KEEP, H // 3)      # 팝업이 쓸 수 있는 높이. 낮은 창에서는 덜 비운다


def place(used, W, H, cols, rows, small, left):
    """이 창 크기에서의 (x, y, 안쪽 너비, 안쪽 높이). 자리가 모자라면 안 겹칠 때까지 줄인다. 그래도 없으면 첫 자리에 겹쳐 놓는다."""
    phone = bool(small) and (W < SMALL_W or H < SMALL_H); H = above_prompt(H)
    if phone: cols, rows = W - 2, small
    cols, rows = max(8, min(cols, W - (2 if phone else 4))), max(1, min(rows, H - (2 if phone else 4)))
    for part in ((1, 1), (1, 0.7), (0.8, 0.7), (0.8, 0.5), (0.6, 0.5), (0.6, 0.35), (0.45, 0.35)):
        c, h = (cols if phone else max(8, int(cols * part[0]))), max(1, int(rows * part[1]))
        if spot := free_spot(used, W, H, c, h, left, 0 if phone else 1, phone): return *spot, c, h
    return (0 if phone or left else max(0, W - cols - 3)), (0 if phone else 1), cols, rows


def open_popup(name, command=None, title=None, cols=68, rows=16, small=0, left=False, split=False, target=None, keep=False, resize=True):
    """칸을 띄우고 번호를 돌려준다. command 가 없으면 프로그램이 없는 빈 칸. small: 작은 화면에서의 줄 수(0: 그대로).
    keep: 같은 이름의 칸을 닫지 않는다. resize: 창 크기가 바뀌면 다시 맞춘다(그림 칸은 비율이 있어서 안 맞춘다)."""
    t = target or os.environ.get("TMUX_PANE") or tmux("display-message", "-p", "#{pane_id}")
    if not t or not tmux("display-message", "-p", "-t", t, "#{pane_id}"): die("not inside tmux" if not t else "no such tmux pane: " + t)
    with alone():
        if not keep: close_popups([name])
        W, H = window(t); x, y, w, h = place(floats(t), W, H, cols, rows, small, left)
        where = ["split-window", "-v", "-b", "-f", "-l", str(rows)] if split else ["new-pane", "-x", str(w + 2), "-y", str(h + 2), "-X", str(x), "-Y", str(y)]      # 2: 테두리
        pane = tmux(*where, "-d", "-t", t, *(["-T", title or name] if not split else []), "-e", "PATH=" + os.environ.get("PATH", os.defpath), "-P", "-F", "#{pane_id}", *(command or ["-E"]))
        if not pane: die("could not open a pane (needs tmux 3.7 or later; or try --split)")
        for k, v in (("@popup", name), ("@popup_size", "%d %d %d %d" % (cols, rows, small, left) if resize and not split else ""), *((("pane-border-status", "top"), ("pane-border-format", BORDER)) if not split else ())):
            tmux("set-option", "-p", "-t", pane, k, v)
        tmux("set-hook", "-w", "-t", pane, HOOK, "run-shell -b %s" % shlex.quote("%s fit --target %s" % (shlex.quote(os.path.realpath(__file__)), tmux("display-message", "-p", "-t", pane, "#{window_id}"))))
    return pane


def fit(target):
    """창 크기가 바뀌면 부른다. 띄운 차례대로 다시 자리를 잡는다."""
    t = target or os.environ.get("TMUX_PANE"); win = tmux("display-message", "-p", "-t", t, "#{window_id}") if t else ""
    if not win: return
    with alone():
        mine = popups(("-t", win)); W, H = window(win)
        if not mine: tmux("set-hook", "-wu", "-t", win, HOOK); return
        ids = {p for p, _, size in mine if size}; used = floats(win, ids)
        for p, _, size in mine:
            if not size: continue
            cols, rows, small, left = map(int, size.split()); x, y, w, h = place(used, W, H, cols, rows, small, left)
            tmux("resize-pane", "-t", p, "-x", str(w + 2), "-y", str(h + 2), ";", "move-pane", "-t", p, "-X", str(x), "-Y", str(y)); used.append([x + 1, y + 1, w, h])


def close_popups(names=None):
    old = [p for p, n, _ in popups() if names is None or n in names]
    for p in old: tmux("kill-pane", "-t", p)
    return len(old)


def main():
    argv = sys.argv[1:]; i = argv.index("--") if "--" in argv else len(argv); argv, command = argv[:i], argv[i + 1:]
    a = argparse.ArgumentParser(prog="popup", usage=argparse.SUPPRESS, description=__doc__.strip(), formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("what", choices=["open", "toggle", "close", "list", "fit", "help"], metavar="COMMAND"); a.add_argument("names", nargs="*", metavar="NAME")
    a.add_argument("--title", help="shown in the border (default: NAME)"); a.add_argument("--cols", type=int, default=68, metavar="N", help="width inside the border (default: 68)")
    a.add_argument("--rows", type=int, default=16, metavar="N", help="height inside the border (default: 16)"); a.add_argument("--small", type=int, default=0, metavar="N", help="height on a small screen (default: as --rows)")
    a.add_argument("--left", action="store_true", help="top left first instead of top right"); a.add_argument("--split", action="store_true", help="a pane across the top instead of a floating one")
    a.add_argument("--target", metavar="PANE", help="tmux pane whose window it opens in (default: this one)"); a.add_argument("--all", action="store_true", help="close: every popup")
    o = a.parse_args(argv)
    if o.what == "help": a.print_help()
    elif o.what == "list": print("\n".join("%s %s" % (p, n) for p, n, _ in popups()) or "no popups")
    elif o.what == "fit": fit(o.target)
    elif o.what == "close":
        if not o.names and not o.all: die("which one? popup close NAME, or popup close --all", 2)
        print("popup: closed %d" % close_popups(None if o.all else o.names))
    else:
        if len(o.names) != 1 or not o.names[0].replace("-", "").replace("_", "").isalnum(): die("give one NAME (letters, digits, - and _)", 2)
        if o.what == "toggle" and close_popups(o.names): print("popup: closed 1"); return
        print(open_popup(o.names[0], command, o.title, o.cols, o.rows, o.small, o.left, o.split, o.target))


if __name__ == "__main__": main()
