"""Claude Code. 상태와 기록은 ~/.claude 의 파일에서 읽는다. 공식 문서에 없는 파일이라, 상태가 없으면 화면으로 대신한다."""
import json, sys
from pathlib import Path
from harness import Harness, pane
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "parallel-assistant"))
import parallel

class ClaudeCode(Harness):
    name, command, BUSY = "Claude", "claude", "esc to interrupt"
    # 에이전트 모드는 여기 적힌 것이 기본이고, 통화에서 말로 바꿀 수 있다
    EXTRA = f"""Skills this needs: pickle and auto-login. Load them now if this conversation has not yet.
Agents: {parallel.SHOW} unless the user chose otherwise."""

    async def state(self):
        """이 창의 Claude Code 가 ~/.claude/sessions 에 적어 두는 상태 (sessionId, status: busy·idle …)."""
        top = await pane(self.target, "pane_pid")
        for f in (Path.home() / ".claude/sessions").glob("*.json"):
            try:
                d = json.loads(f.read_text()); p = str(d["pid"])
                while p not in ("0", "1", top): p = Path(f"/proc/{p}/stat").read_text().rsplit(")", 1)[1].split()[1]      # 부모로 올라간다
                if p == top: return d
            except (OSError, ValueError, KeyError): continue
        return {}

    async def session(self): return (await self.state()).get("sessionId")

    async def working(self):
        if st := (await self.state()).get("status"): return st == "busy"
        return await super().working()

    def records(self, sid, mark):
        for f in (Path.home() / ".claude/projects").glob(f"*/{sid}.jsonl") if sid else []: yield from f.open(errors="replace")

    def said(self, d):
        if d["type"] != "assistant" or not isinstance(d["message"]["content"], list): return []
        return [c.get("text") for c in d["message"]["content"] if c.get("type") in ("text", "tool_use")]
