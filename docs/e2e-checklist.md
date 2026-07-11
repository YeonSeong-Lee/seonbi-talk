# 실기기 E2E 체크리스트 (AC12)

`recommend_replies`/`check_paste_safety` 자체는 pytest 로 자동 검증되고, OAuth
플로우와 무저장 원칙은 `scripts/canary_test.py` 로 자동 검증됩니다. 하지만
"Claude 앱에 커스텀 원격 MCP 커넥터를 실제로 등록하고 모바일에서 쓸 수 있는가"는
claude.ai UI 조작이 필요해 **자동화할 수 없고 사용자가 직접 수행**해야 합니다.
아래 체크리스트를 따라 확인하세요.

전제(자동 검증 완료 후 진행): [`deploy/README.md`](../deploy/README.md) 절차로
`docker compose up` 이 완료되어 `https://<your-domain>` 이 공개 접속 가능한 상태.

## 1. 웹(claude.ai)에서 커넥터 등록

- [ ] claude.ai 로그인 → Settings → Connectors (또는 조직 Admin 설정) 로 이동.
- [ ] "Add custom connector" (또는 동일 기능) 선택, MCP 서버 URL 로
      `https://<your-domain>/mcp` 입력.
- [ ] Claude 가 자동으로 DCR(`POST /register`)을 수행하고 OAuth 로그인 화면(본
      서버의 `/authorize` 로그인 폼)으로 리다이렉트되는지 확인.
- [ ] `.env` 의 `OAUTH_USER_ID`/평문 비밀번호로 로그인 → claude.ai 로 정상
      리다이렉트되며 커넥터가 "연결됨" 상태로 표시되는지 확인.
- [ ] 새 대화에서 커넥터 툴(`recommend_replies`, `check_paste_safety`)이
      목록에 나타나는지 확인.

## 2. 웹에서 기능 확인

- [ ] 격식 있는 대화 상황을 하나 입력해 `recommend_replies` 호출 → 답변
      가이던스(thin) 또는 후보(thick)가 정상 반환되는지 확인.
- [ ] 반환된 답변 후보 하나를 `check_paste_safety` 로 검사해 `safe: true` 및
      위반 없음을 확인(README 의 [한계](../README.md#thin-모드와-복붙-안전의-한계)
      절 참고 — 통과해도 사람이 한 번 더 읽어보세요).

## 3. 모바일(iOS/Android)에서 확인 — 커넥터는 웹에서 등록, 모바일은 로그인만

`.omc/research/connector-facts.md` §1 근거: 모바일에서 커넥터를 새로 "등록"하는
기능은 베타이고, 공식 권장 경로는 **1번에서 웹으로 등록한 커넥터를 모바일에서는
로그인만 하면 자동으로 쓸 수 있는 흐름**입니다.

- [ ] Claude 모바일 앱(iOS 또는 Android)에 동일 계정으로 로그인.
- [ ] 새 대화를 열었을 때 1번에서 등록한 커넥터가 자동으로 사용 가능한지 확인
      (재등록 불필요).
- [ ] 모바일에서 `recommend_replies` 를 한 번 호출해 정상 동작을 확인.

## 4. 인증 실패/거부 경로 확인 (선택, 보안 회귀 방지용)

- [ ] 잘못된 비밀번호로 로그인 시도 → 거부되는지 확인.
- [ ] (선택) 로그인 5회 연속 실패 시 일시적으로 rate limit(429) 이 걸리는지 확인.

## 5. 결과 기록

이 체크리스트를 통과한 날짜/커밋 해시/테스트한 클라이언트(웹·iOS·Android)를
아래에 남겨 다음 릴리스 검증 시 참고하세요.

| 날짜 | 커밋 | 웹 | iOS | Android | 비고 |
|---|---|---|---|---|---|
| (미기록) | | | | | |
