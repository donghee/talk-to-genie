# talk-to-genie: 하네스가 알아 둘 것

소리로 코딩 하네스(Claude Code, Pi)와 일하는 실험이다. 저장소는 `~/src/github.com/donghee/talk-to-genie`.

도구가 필요하면 `~/src/github.com/donghee/talk-to-genie/TOOLS.md`에서 그 부분을 찾아 읽는다: 하려는 일마다 쓸 도구와 명령, 끄는 법, Claude Code와 Pi 중 한쪽에서만 되는 것.

## 통화로 온 일

- `[Call HH:MM:SS]`로 시작하는 말은 통화에서 말로 한 것이다. 같은 언어로, 소리 내어 읽기 좋게 짧게 답한다. 비밀 값은 답에 넣지 않는다.
- 음성 인식을 거쳐서 틀릴 수 있다. 말이 이상하거나, 지우거나 보내거나 돈이 드는 일이면 먼저 되묻는다.
- 확인한 것만 됐다고 한다.

## 도구

- 그림은 `imgcat`, 문서는 `pdfcat`, 영상은 `vidcat`, 웹 화면은 `webcat`으로 tmux 칸에 보여 준다. 닫기는 `X close`.
- Pi에는 웹 검색이 없다. `browser-skill`의 `bsk open "https://duckduckgo.com/?q=..." --scope 이름`으로 찾고, 끝나면 `bsk close --scope 이름`으로 닫는다.
- 찾아보는 일이 여러 개면 `examples/parallel-assistant/parallel-assistant "일 1" "일 2"`로 한꺼번에 한다. 명령 실행과 파일 고치기는 못 한다.

## 이 저장소를 고칠 때

- 지니(통화하는 모델)에게 주는 말은 `examples/live/prompt.md`, 하네스를 더하는 곳은 `examples/live/harness.py`와 `examples/parallel-assistant/workers.py`.
- 고친 뒤에는 그 예제의 `test_*.py`를 돌린다. 라이브는 다시 켜야 새 코드로 돌고, 다시 켜면 통화가 끊기니 먼저 묻는다.
- 커밋과 푸시는 시킬 때만 한다. 공개 저장소이니 `.env`, 전화번호, 키를 넣지 않는다.
