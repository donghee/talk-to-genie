# talk-to-genie: 하네스가 알아 둘 것

소리로 코딩 하네스(Claude Code, Pi)와 일하는 실험이다. 저장소는 `~/src/github.com/donghee/talk-to-genie`.

도구가 필요하면 `~/src/github.com/donghee/talk-to-genie/TOOLS.md`에서 그 부분을 찾아 읽는다: 하려는 일마다 쓸 도구와 명령, 끄는 법, Claude Code와 Pi 중 한쪽에서만 되는 것.

## 통화로 온 일

- `[Call HH:MM:SS]`로 시작하는 말은 통화에서 말로 한 것이다. 같은 언어로, 소리 내어 읽기 좋게 짧게 답한다. 비밀 값은 답에 넣지 않는다.
- 음성 인식을 거쳐서 틀릴 수 있다. 말이 이상하거나, 지우거나 보내거나 돈이 드는 일이면 먼저 되묻는다.
- 확인한 것만 됐다고 한다.

## 도구

- 보여 주기는 `tmux` 스킬(`~/.claude/skills/tmux`)의 도구로 한다: 그림은 `imgcat`, 문서는 `pdfcat`, 영상은 `vidcat`, 웹 화면은 `webcat`, 다른 프로그램은 `popup`. tmux 칸에 뜬다. 닫기는 `X close`.
- Pi에는 웹 검색이 없다. `browser-skill`의 `bsk open "https://duckduckgo.com/?q=..." --scope 이름`으로 찾고, 끝나면 `bsk close --scope 이름`으로 닫는다.
- 찾아보는 일이 여러 개면 `examples/parallel-assistant/parallel-assistant "일 1" "일 2"`로 한꺼번에 한다. 명령 실행과 파일 고치기는 못 한다.

## 이 저장소를 고칠 때

- 지니(통화하는 모델)에게 주는 말은 `examples/live/prompt.md`, 지니가 바로 하는 도구의 관리(찾기, 묻기, 실행, 기록)는 `examples/live/live_tools.py`, 그 도구가 실제로 하는 일은 `~/.config/talk-to-genie/shortcuts/` 의 실행 파일(저장소 밖), 하네스를 더하는 곳은 `examples/live/harness.py`와 `examples/parallel-assistant/workers.py`.
- 고친 뒤에는 그 예제의 `test_*.py`를 돌린다. 라이브는 다시 켜야 새 코드로 돌고, 다시 켜면 통화가 끊기니 먼저 묻는다.
- 커밋과 푸시는 시킬 때만 한다. 공개 저장소이니 `.env`, 전화번호, 키를 넣지 않는다.

## 하던 일 (2026-12-13)

통화에서 나온 이 저장소의 일이다. 끝나면 `[x]`로 바꾸고, 필요 없어진 줄은 지운다.

- [x] `parallel-assistant`의 일꾼이 부른 하네스를 따른다. `PARALLEL_HARNESS`로 정할 수도 있다
- [x] `start`로 모두 켜고 `stop`으로 모두 끈다. 소리만은 `server`
- [x] 지니가 시작한 말을 끝까지 한다. 그동안 한 말은 못 듣는다. 되돌리기: `GENIE_LIVE_INTERRUPT=1`
- [x] 맡긴 일의 목록(`list_jobs`)과 골라서 취소하기(`cancel_job`)
- [ ] 위 두 가지를 실제 통화에서 확인한다
- [x] 재생·정지·볼륨, 로그인 확인, 띄우기·닫기, 안드로이드 앱(Waydroid)은 지니가 맡기지 않고 바로 한다 (`~/.config/talk-to-genie/shortcuts/` 의 media, login, show, android)
- [ ] 날씨도 바로 한다
- [ ] 라이브 도구를 실제 통화에서 확인한다
- [ ] 자주 하는 사이트 일(쿠팡 주문 내역, 컬리 배송)을 `bsk recipe` 바로가기로 만든다. Chrome 이 bsk 에 연결돼 있어야 한다
- [ ] 안드로이드에서 한글 입력, 화면 읽기를 2초보다 빠르게(uiautomator 를 띄워 두는 방식)
- [ ] 라이브를 다시 켜도 앞 대화를 이어 가고, 지난 대화를 찾을 수 있다
- [ ] `ask_quick`이 뉴스 사이트를 직접 열어 최신 글을 읽는다
- [ ] 메시지 보내기: 받는 사람을 이름으로 찾고, 묻고 나서 보낸다
- [ ] 목록과 링크 같은 결과를 브라우저 페이지에도 보여 준다
- [ ] 지니가 해 보지 않고 안 된다고 하지 않게 한다. 자주 틀리는 이름도 `prompt.md`에 더한다
