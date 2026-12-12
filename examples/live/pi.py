"""Pi (pi-coding-agent). 기록은 ~/.pi/agent/sessions/<폴더>/<시각>_<이름>.jsonl 에 한 줄씩 쌓인다 (Pi 의 docs/session-format.md)."""
import json, os, re
from pathlib import Path
from harness import Harness, pane, screen

class Pi(Harness):
    name, command = "Pi", "pi"
    ENTER = "M-Enter"      # 일하는 중이면 끝난 뒤에 이어서 한다. 그냥 Enter 는 하던 일에 끼어들어서, 앞일의 답이 빠질 수 있다
    BUSY = r"(?m)^── [⠀-⣿] "      # 입력칸 위의 "── ⠧ Working ──", "── ⠴ Retrying (2/3) …"

    EXTRA = """Skills, when a job needs them: read ~/.claude/skills/pickle/SKILL.md (how to work) and ~/.claude/skills/auto-login/SKILL.md (sites that need a login)."""

    def files(self):
        """기록 파일, 최근에 쓴 것부터."""
        d = Path(os.environ.get("PI_CODING_AGENT_DIR") or Path.home() / ".pi/agent") / "sessions"
        return sorted(d.glob("*/*.jsonl"), key=lambda f: f.stat().st_mtime, reverse=True)

    async def session(self):
        """이 창의 폴더에서 가장 최근에 쓴 기록. Pi 는 첫 부탁을 받은 뒤에야 파일을 만든다."""
        cwd = await pane(self.target, "pane_current_path")
        for f in self.files()[:50]:
            try:
                with f.open() as o:
                    if json.loads(o.readline()).get("cwd") == cwd: return str(f)
            except (OSError, ValueError): continue

    async def fresh(self):
        """/new 뒤 첫 부탁을 받기 전. 새 기록 파일이 아직 없어서 session() 은 앞 대화를 준다. 아래쪽 줄에 쓴 토큰(↑ ↓)이 없고 0.0% 로 시작한다."""
        return bool(re.search(r"(?m)^\s*0\.0%/", "\n".join((await screen(self.target)).splitlines()[-3:]))) and not await self.working()

    def records(self, sid, mark):
        """mark 가 든 가장 최근 기록. 같은 폴더에서 Pi 가 둘 돌아도 섞이지 않게 파일 이름(sid)이 아니라 표시로 찾는다."""
        for f in self.files()[:10]:
            if mark in (t := f.read_text(errors="replace")): return self.until_next(t.splitlines(), mark)
        return []

    def until_next(self, lines, mark):
        """mark 의 일이 끝나고 다음 부탁이 시작되는 곳까지."""
        seen = done = False
        for line in lines:
            try: m = json.loads(line).get("message") or {}
            except ValueError: continue
            if done and m.get("role") == "user": return
            seen = seen or mark in line; done = seen and m.get("role") == "assistant" and m.get("stopReason") not in (None, "toolUse")      # 끊긴 일(aborted)도 끝난 것이다
            yield line

    def said(self, d):
        m = d["message"]
        if m["role"] != "assistant" or not isinstance(m["content"], list): return []
        return [c.get("text") for c in m["content"] if c.get("type") in ("text", "toolCall")]
