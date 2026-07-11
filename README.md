# seonbi-talk 선비톡

직장상사·교수님처럼 **격식이 필요한 상대와 카카오톡할 때 답변을 추천**해 주는 MCP(Model Context Protocol) 서버 프로젝트입니다.

단순 답장 생성이 아니라, **존댓말·높임법의 정확성**과 **데일 카네기 「인간관계론」의 설득 원칙**을 함께 적용해 관계를 해치지 않는 답변 후보를 제안하는 것을 목표로 합니다.

## 핵심 아이디어

- **문제**: 상사·교수님 같은 어려운 상대에게 카톡 답장을 쓸 때, 문법은 맞아도 격식·어조·설득 전략이 어긋나면 관계에 실질적 피해가 생긴다.
- **접근**: 대화 맥락 + 상대 프로필(하십시오체/해요체 등) + 상황유형(요청/거절/사과/보고/일정조율/감사/설득)을 입력받아, 전략 라벨이 붙은 답변 후보 여러 개를 근거와 함께 추천한다.
- **차별화 레이어**: 카네기 설득 원칙을 상황별로 매핑 — 예) *거절 = 감사 선행 → 제약 인정 → 대안 제시*, *사과 = 즉시·분명한 인정*, *요청 = 상대의 관심사 관점에서 프레이밍*.
- **복붙 안전 (best-effort)**: 추천 본문에는 '보낼 메시지' 외에 아무것도 넣지 않는 것이 목표입니다. AI의 후속 질문(*"혹시 톤을 더 달달하게 바꿔드릴까요?"*)이나 설명·라벨이 섞인 채 그대로 전송되는 참사를 스키마 분리 + 정규식 기반 검증으로 최대한 차단합니다 — 다만 아래 [한계](#thin-모드와-복붙-안전의-한계) 절을 꼭 읽어주세요. 보내기 전 초안을 검사하는 `check_paste_safety` 툴도 제공(ChatGPT 등 타 AI 초안 검사 가능).

## 설계 원칙

우선순위: **존댓말/높임 정확성 > 카네기 설득 전략 > 사용자 페르소나**

## thin 모드와 복붙 안전의 한계

**꼭 읽어주세요 — 과신하지 마세요.**

- `recommend_replies` 는 **thin 계약**입니다: 서버는 완성된 답변 텍스트를 만들지 않고, 전략·제약·존댓말 규칙을 "가이던스"로만 반환합니다. 실제 답변 문장은 이 가이던스를 받은 **호스트 LLM(예: claude.ai 안의 Claude)**이 생성합니다. 즉 서버가 호스트 LLM의 출력을 강제로 통제할 수는 없습니다.
- `check_paste_safety` 는 정규식 패턴 목록(`src/seonbi_talk/patterns.py`)으로 메타질문·플레이스홀더·AI 자기언급·마크다운 서식 등 **알려진 실패 패턴**을 탐지하는 **best-effort 안전망**입니다. 학습된 분류기가 아니라 정규식이므로:
  - 패턴에 없는 새로운 형태의 AI 티(예: 목록에 없는 어투의 메타 질문)는 탐지하지 못할 수 있습니다.
  - 과탐지(정상 문장을 위반으로 오판) 가능성도 있습니다 — 이 경우 `cleaned_text` 변경률이 큰 편이면 `safe=False` 로 보수적으로 처리합니다.
  - **결론**: 이 툴을 통과했다고 해서 100% 안전이 보장되는 것은 아닙니다. 특히 격식이 중요한 상대에게 보내기 전에는 **사람이 최종 한 번 더 읽어보는 것을 권장**합니다.
- **존댓말/높임법 검증도 휴리스틱입니다**: `register`(하십시오체/해요체) 판정은 문장 종결어미 패턴 매칭(`HASIPSIO_ENDING_RE`/`HAEYO_ENDING_RE`)에 기반합니다. 종결어미 외의 문장 중간 높임 오류(예: 주체 높임 조사 누락, 객체 높임 동사 오용)까지 문법적으로 완전히 검증하지는 않습니다.

## 데이터·프라이버시 (중요)

카카오톡은 개인 채팅을 읽는 공식 API를 제공하지 않으며, 화면 자동 읽기·자동 전송 등의 자동화는 이용약관 위반으로 **계정 정지 위험**이 있습니다.

→ 본 프로젝트는 **사용자가 직접 대화를 복사해 붙여넣는(수동)** 방식만 사용합니다. 자동 수집/자동 발송을 하지 않습니다.

→ **개인정보를 저장하지 않습니다 (무저장 원칙)**: 대화 내용·상대 정보·말투 샘플은 요청 처리 중 메모리에만 존재하고 즉시 폐기되며, 파일·서버 로그 어디에도 남기지 않습니다(app 기동 시 자동 활성화되는 메타데이터 전용 로거가 메서드/경로/상태코드/소요시간 같은 정보만 기록하고 대화 내용은 로거 호출 인자로 전달되지 않습니다 — `src/seonbi_talk/logging_config.py`). 실명 대신 별칭·역할(예: "교수님", "팀장")만으로 동작하고, 반복 입력의 번거로움은 개인정보가 아닌 **내장 역할 프리셋**(`professor-formal` 등 일반 템플릿)으로 해결합니다. 단, thick 모드에서는 답변 생성을 위해 대화가 Anthropic API 로 전송됩니다(저장과는 별개) — thin 모드는 호스트 앱 밖으로 나가지 않습니다.

이 무저장 주장은 `scripts/canary_test.py` 로 실제 배포 스택에 대해 검증할 수 있습니다 — 고유한 카나리 문자열을 대화/초안에 넣어 호출한 뒤, 컨테이너 파일시스템 전체와 로그를 grep 해서 부재를 확인합니다.

## 아키텍처

- Python + 공식 MCP SDK(FastMCP), Starlette/uvicorn.
- **전송은 Streamable HTTP 단일 지원**이 프로덕션 배포 방식입니다(구형 HTTP+SSE 는 미지원). `stdio` 전송은 **로컬 개발/디버깅 전용**이며(`seonbi-talk` 콘솔 스크립트 또는 `python -m seonbi_talk.server`), 공개 배포에는 쓰이지 않습니다.
- 두 가지 모드:
  - **thin**(기본): 서버는 가이던스만 반환, 호스트 LLM이 답변 텍스트 생성.
  - **thick**(옵션, `ANTHROPIC_API_KEY` 설정 시): 서버가 Anthropic API 로 답변을 직접 생성 + 자체 lint 재생성 루프.
- **인증**: OAuth 2.0(Authorization Code + PKCE S256 + DCR, RFC 7591) 무상태 서명 JWT(`src/seonbi_talk/auth/`) — 토큰 저장소 없이 서버 재시작 후에도 동일 `JWT_SECRET` 이면 토큰이 유효합니다. `AUTH_MODE=none` 으로 무인증 폴백도 가능(권장하지 않음, 초기 배포/로컬 테스트용).
- **프로덕션 진입점**: `src/seonbi_talk/app.py` — FastMCP Streamable HTTP 앱 + OAuth 라우트 + Bearer 인증 미들웨어를 하나의 ASGI 앱으로 결합.
- 툴:
  - `recommend_replies(conversation, contact_profile, situation, tone, must_include, must_avoid, style_samples, candidate_count)` — 답변 가이던스(thin) 또는 답변 후보(thick) 반환.
  - `check_paste_safety(draft, contact_profile)` — 전송 전 복붙 안전 검사(best-effort, 위 한계 참고).

## 배포

```bash
cp .env.example .env   # 값 채우기 (JWT_SECRET, OAUTH_USER_ID/PASSWORD_HASH, PUBLIC_URL 등)
docker compose up -d --build
```

- 도메인 A레코드가 서버 공인 IP를 가리키면 Caddy 가 자동으로 Let's Encrypt TLS 인증서를 발급합니다.
- 공인 IP를 열고 싶지 않다면 `deploy/cloudflare-tunnel.md` 의 Cloudflare Tunnel 대안을 참고하세요.
- 신규 VM에서의 전체 재현 절차, 컨테이너 하드닝 세부사항(read-only rootfs, non-root, 볼륨 없음)은 [`deploy/README.md`](deploy/README.md) 참고.
- Claude 앱(웹/데스크톱/모바일)에 커넥터로 등록하는 방법은 [`docs/e2e-checklist.md`](docs/e2e-checklist.md) 참고 — claude.ai 커스텀 원격 MCP 커넥터의 OAuth DCR/PKCE/Streamable HTTP 지원 근거는 [`.omc/research/connector-facts.md`](.omc/research/connector-facts.md) 에 정리되어 있습니다.

## 설계 문서

- [설계 스펙](.omc/specs/deep-dive-mcp-kakaotalk-reply-recommender.md)
- [설계 트레이스(조사 기록)](.omc/specs/deep-dive-trace-mcp-kakaotalk-reply-recommender.md)
- [CHANGELOG](CHANGELOG.md)

## 개발

```bash
uv sync
uv run pytest
uv run ruff check .

# 로컬 stdio 개발 서버 (인증 없음, 배포용 아님)
uv run seonbi-talk
```

## 라이선스

TBD
