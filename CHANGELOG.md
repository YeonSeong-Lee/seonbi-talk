# Changelog

이 프로젝트는 [Keep a Changelog](https://keepachangelog.com/ko/1.0.0/) 형식을
따르되, im-not-ai 벤치마킹 교훈(계획서 §2-10)에 따라 각 결정의 **이유**를 함께
남깁니다 — 나중에 "왜 이렇게 했더라"를 다시 조사하지 않아도 되도록.

## [0.1.1] — 보안 수정 라운드 (team-verify 결함 대응)

### 게이트: 보안 리뷰(verify-security) 결함 확정 → team-fix 라운드

- `verify-ac`: 162 passed + 1 skipped(정당한 skip) 재실행 + 라이브 Docker 빌드·구동으로
  non-root/read-only/401 실증 — 가짜완료 0건, AC1~AC12 전항목 근거 확보(AC11만
  PARTIAL).
- `verify-security`: CRITICAL/HIGH 0건, MEDIUM 5건, LOW 4건 확인 →
  APPROVE_WITH_FIXES.
- **왜 지금 고치는가**: 배포 전 마지막 검증 라운드에서 나온 결함을 다음 릴리스로
  미루면 그 위험이 실사용자에게 노출된 채로 방치되므로, 확정된 결함은 즉시 팀
  fix 라운드로 넘겨 처리한다.

### Fixed — 인증/인가 (F1, F2, F4, F5, F7, F8)

- F1[M] OAuth authorization code 단일사용(jti 기록/대조)을 강제해 TTL 내
  재사용(replay) 공격을 차단.
- F2[M] DCR 클라이언트 등록에 동의 화면을 추가하고 redirect_uri 허용 범위를
  제한해, 임의의 https redirect_uri 로 인가 코드가 탈취되는 피싱 경로를 봉쇄.
- F4[M] JWT_SECRET 최소 길이/플레이스홀더 값 검증을 기동 시점에 강제해, 약한
  비밀키로 배포되는 것을 원천 차단.
- F5[M] 로그인 rate limit 이 Caddy 뒤에서 단일 IP 버킷으로 뭉치는 문제를
  forwarded_allow_ips 설정으로 교정.
- F7[L] middleware 경로 prefix 매칭을 정규화해 심층방어 계층을 강화(직접 악용
  경로는 확인되지 않았으나 방어 격차를 축소).
- F8[L] `AUTH_MODE=none` 상태로 공개 배포되는 것을 막는 가드를 추가.
- **왜**: 위 6건은 모두 정상 흐름에서는 드러나지 않지만 공격자가 의도적으로
  악용하면 인증/인가 경계를 우회하거나 약화시킬 수 있는 결함이었다 — 개별
  심각도는 MEDIUM~LOW 지만 인증 계층에 누적되면 신뢰 경계 전체가 흔들리므로 한
  라운드에서 함께 처리했다.

### Fixed — 로깅 통합 (F6)

- `logging_config.py` 가 `app.py` 기동 시 `configure_metadata_logging()` 호출로
  실제 활성화되도록 통합. 이전에는 모듈은 존재했지만 어디서도 호출되지 않는 죽은
  코드였는데, README/CHANGELOG/deploy-README 는 이미 활성화된 것처럼 서술하고
  있어 문서와 실제 동작이 어긋나 있었다.
- **왜**: "서버 로그는 메타데이터만 기록한다"는 무저장 원칙의 핵심 근거가 실제로는
  아무 로거도 붙어있지 않은 상태였다면, 문서가 실재하지 않는 보호를 약속하는
  셈이 된다 — 코드와 문서를 함께 고쳐 실제 동작과 서술을 일치시켰다.

### Fixed — 프롬프트 인젝션 델리미터 브레이크아웃 (F3)

- `wrap_conversation_data` 가 사용자 입력을 이스케이프 없이 고정 델리미터
  (`=== CONVERSATION_DATA_START/END ===`)로만 감싸던 것을, 요청마다
  `secrets.token_hex` 기반 랜덤 nonce 를 델리미터에 붙이는 방식으로 변경
  (`=== CONVERSATION_DATA_START_<nonce> ===`). 추가로 사용자 입력 내
  `CONVERSATION_DATA_START`/`_END` 마커 패턴을 제로폭 문자로 중화하는 방어를
  더했다.
- `tests/fixtures/injection_corpus.py` 에 델리미터 브레이크아웃 회귀 케이스 2건을
  추가(기존 12건 유지, 총 14건).
- **왜**: 델리미터가 고정 문자열이면 사용자가 대화 텍스트 안에 종료 델리미터를
  그대로 적어 데이터 경계를 탈출하고 그 뒤에 지시문을 이어 붙이는 공격이
  가능했다. nonce 는 요청마다 달라 공격자가 미리 알거나 흉내 낼 수 없고, 마커
  중화는 설사 우연히 패턴과 비슷한 텍스트가 나오더라도 문자 그대로 일치하지
  않게 만드는 방어-심층(defense-in-depth) 계층이다.

### 문서 정합화

- `deploy/README.md`, `compose.yaml`: `app` 서비스에 `ports:`(호스트 포트 게시)를
  절대 추가하지 말라는 경고를 고정 — FastMCP 의 DNS-rebinding 방지가 Caddy 의
  Host 헤더 재작성에 의존하고, 이 보호 자체는 `app` 이 `expose` 로만 노출되어
  Caddy 를 거치지 않고는 도달 불가능하다는 네트워크 격리 전제 위에서만
  유효하기 때문.
- README/CHANGELOG 의 로깅 서술을 "app 기동 시 메타데이터 전용 로깅이 자동
  활성화됨"으로 갱신 — 위 F6 통합 이후 실제 동작과 서술을 일치시키기 위함.

### 수정 제외(기록만)

- F9[L] thick 일일 상한이 인메모리 리셋되는 한계 — 코드 주석·설계상 한계로 수용.
- pydantic `UserWarning`, `httpx` deprecation 경고 — 기능과 무관한 cleanup 후보로
  남겨둠.
- ruff 보안 룰 미포함, CI `pip-audit` 부재 — 별도 security 패스/후속 과제로 분리.

## [0.1.0] — 초기 구현 (Phase 0~6)

### 게이트: claude.ai 커스텀 원격 MCP 커넥터 사실 검증

- 모바일(iOS/Android) Claude 앱에서 커스텀 원격 MCP 커넥터 사용 가능 여부, 인증
  방식(no-auth/OAuth DCR/커스텀 헤더), 전송 방식(Streamable HTTP/SSE)을 공식
  문서 기준으로 검증 — `.omc/research/connector-facts.md`.
- **왜**: 이 프로젝트의 핵심 UX("모바일에서 씀")가 기술적으로 성립하지 않으면
  이후 구현이 전부 무의미했기 때문에, 코드를 짜기 전에 먼저 확인했다.
- 결과: GATE PASS — 웹에서 등록하면 모바일에서 자동 사용 가능, OAuth DCR·
  Streamable HTTP 공식 지원 확인.

### Added — 코어 도메인 (Phase 1)

- `schemas.py`: `Conversation`/`ContactProfile`/`Situation`/`Register` 등 pydantic
  스키마. 우선순위 규약(명시 필드 > preset > 대화 추론)을 `resolved_*` 메서드로
  구현.
- `parser.py`: 카카오톡 원문 텍스트 파싱.
- `patterns.py`: paste-safety 정규식 패턴 SSOT(S1/S2/S3 심각도 계층) — im-not-ai
  교훈 #1·#2 차용.
- `lint.py`: `check_paste_safety` 순수 로직. 과교정 방지 상한(변경률 30%
  경고/50% 클리닝 포기) — im-not-ai 교훈 #3.
- `carnegie.py`: 상황별 카네기 설득 전략 매핑.

### Added — thin 모드 MCP 서버 (Phase 2)

- `server.py`: FastMCP 기반 `recommend_replies`/`check_paste_safety` 툴 등록.
- **왜 thin 이 기본인가**: 서버가 완성된 답변 텍스트를 생성하지 않고 호스트
  LLM에게 가이던스만 주는 구조로, Anthropic API 키 없이도(무료 사용자도) 즉시
  쓸 수 있고, 대화 내용이 서버 프로세스 경계를 넘지 않는다.
- 전송은 Streamable HTTP 단일 지원으로 결정(구형 SSE 미지원) — claude.ai 커넥터
  요구사항과 장기 유지보수 비용을 함께 고려.

### Added — OAuth 2.0 인증 (Phase 3)

- `auth/`: Authorization Code + PKCE(S256 필수) + DCR(RFC 7591), 무상태 서명
  JWT(HS256).
- **왜 무상태인가**: "대화 내용을 저장하지 않는다"는 무저장 원칙을 인증
  레이어까지 일관되게 적용하기 위해, DCR로 등록된 클라이언트 정보와 authorization
  code 자체를 서버가 서명한 JWT로 인코딩해 돌려준다 — 어떤 디스크/DB 레코드도
  두지 않는다. 그 결과 프로세스를 재시작해도(같은 `JWT_SECRET` 이면) 발급된
  토큰이 계속 유효하다(AC6).
- bcrypt 기반 단일 사용자 로그인 + 메모리 rate limiter(5회/60초).

### Added — thick 모드 (Phase 4)

- `thick/`: `ANTHROPIC_API_KEY` 설정 시 서버가 Anthropic API 로 답변 후보를
  직접 생성 → lint 검사 → 위반 시 최대 2회 재생성.
- **왜 재생성 상한을 2로 뒀는가**: im-not-ai 가 다중 에이전트 파이프라인(25분)
  에서 단일 호출 fast path(3.5분)로 회귀한 역사(교훈 #8)를 따라, 호출 체인
  길이를 처음부터 캡했다.
- 일일 요청 상한(`DAILY_REQUEST_CAP`)으로 비용 폭주 방지.

### Added — Docker 배포 (Phase 5, 5.5)

- `Dockerfile`(multi-stage, non-root), `compose.yaml`(`app` + `caddy`), Caddy
  자동 TLS, `deploy/cloudflare-tunnel.md` 대안.
- `app` 컨테이너: `read_only: true` + `tmpfs: /tmp` + 볼륨 없음 — 무저장 원칙을
  런타임 레벨에서도 강제.
- `app.py`: OAuth 라우트 + Bearer 미들웨어 + FastMCP Streamable HTTP 앱을 하나로
  결합하는 프로덕션 ASGI 진입점. `AUTH_MODE=oauth|none` 지원.
- **설계 변경 — sidecar 우회 제거**: 처음에는 FastMCP 가 host 를 `127.0.0.1` 로
  하드코딩 생성해서(`server.py` 를 고치지 않기 위해) Caddy 를
  `network_mode: "service:app"` 사이드카로 붙였다. 이후 `app.py` 가 FastMCP 의
  내장 러너 대신 자체 `uvicorn.run(host=..., port=...)` 를 호출하도록 바꾸면서
  `0.0.0.0` 바인딩이 가능해졌고, 일반 브리지 네트워크(`caddy` → `app:8000`)로
  되돌렸다 — 더 단순하고 통상적인 Docker 네트워킹.
  - 단, FastMCP 의 DNS-rebinding 방지는 바인딩 주소가 아니라 요청의 **Host
    헤더**를 검사하므로(`127.0.0.1`/`localhost` 패턴만 허용), Caddy 가
    `header_up Host localhost:8000` 으로 재작성해야 하는 점은 그대로 남았다 —
    `deploy/Caddyfile` 에 이유를 명시.
- `logging_config.py`: 메타데이터 전용 로거(method/path/status/duration/IP), `app.py`
  기동 시 `configure_metadata_logging()` 자동 호출로 활성화 — 대화 내용이 로그 호출
  인자로 전달되는지 AST 기반 회귀 테스트로 감시.

### Added — 최종 검증·문서 (Phase 6)

- `scripts/canary_test.py`: 고유 카나리 문자열을 대화/초안에 넣어 실제
  `docker compose` 스택에 대해 `recommend_replies`/`check_paste_safety` 를
  호출한 뒤, `app`/`caddy` 컨테이너 전체 파일시스템과 로그를 grep 해서 부재를
  확인(AC3). read-only rootfs 쓰기 거부도 같이 확인.
- README 정직화:
  - 전송 방식 모순 수정(과거 README 는 "stdio + HTTP" 를 나란히 배포 대상처럼
    적었으나, 실제로는 Streamable HTTP 만 배포용이고 stdio 는 로컬 개발
    전용이다).
  - thin 모드 복붙 안전이 "보장"이 아니라 **정규식 기반 best-effort 안전망**임을
    명시 — im-not-ai 교훈 #9("정직한 한계 고지").
  - 존댓말/높임법 검증이 종결어미 패턴 매칭에 기반한 휴리스틱이며, 문장 중간
    높임 오류까지 완전히 잡아내지 못함을 명시.
- `deploy/README.md`: 신규 VM + 도메인 A레코드 → `docker compose up` 재현 절차.
- `docs/e2e-checklist.md`: 실기기(웹/iOS/Android) 커넥터 등록·사용 확인은
  자동화할 수 없어 사용자 수행 체크리스트로 문서화(AC12).
