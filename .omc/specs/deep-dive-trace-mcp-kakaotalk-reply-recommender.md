# Deep Dive Trace: mcp-kakaotalk-reply-recommender

## Observed Result / Problem Statement
카카오톡 대화 중 답변을 추천해 주는 MCP 서버를 만들고자 함. 주 사용 상황은 직장상사·교수님처럼 어렵고 격식이 필요한 상대와 카톡할 때. (그린필드 — 기존 코드 없음)

## Ranked Hypotheses
| Rank | Hypothesis | Confidence | Evidence Strength | Why it leads |
|------|------------|------------|-------------------|--------------|
| 1 | 프로젝트 성패의 핵심은 "카톡 대화 내용을 어떻게 확보하느냐"다 — 카톡은 개인 채팅 읽기용 공식 API가 없음 | High | Strong (공식 문서 검증) | 데이터 입력 경로가 없으면 나머지 설계가 무의미. 자동화는 ToS/계정정지 리스크 |
| 2 | 서버는 얇게(thin) — 대화 맥락을 구조화하고 호스트 LLM이 생성. 단 MCP sampling은 미지원이라 대안 필요 | High | Strong (spec + client 이슈 검증) | 아키텍처가 API키/비용/오프라인 여부를 좌우 |
| 3 | 진짜 어려운 건 유창한 한국어가 아니라 화용론(존댓말 레벨·체면·상황유형)의 정확한 모델링 | Medium-High | Moderate (도메인 추론) | 잘못된 격식은 관계에 실질 피해 → 제품 존재 이유 자체 |

## Evidence Summary by Hypothesis
- **H1 (데이터 접근)**: Kakao Developers "메시지 보내기" API는 **send-only** (나에게/동의한 친구에게 전송만). 개인 채팅 **읽기** 엔드포인트/스코프 없음. 실제 한국 자동응답 앱(예: bssm-oss/kakao-talk-auto-bot)은 Kakao API를 우회해 Android NotificationListenerService로 메시지를 읽음 → 공식 읽기 경로 부재의 정황 확인. 카톡 운영정책은 자동화/매크로 금지 + 계정 제재 명시.
- **H2 (아키텍처)**: MCP `tools` 프리미티브가 적합(`outputSchema`/`structuredContent`로 랭크된 후보 반환 가능). "얇은 서버"의 정석 브릿지인 `sampling/createMessage`는 **Claude Desktop·Claude Code에서 미구현**(GitHub anthropics/claude-code#1785). 따라서 현실적 thin 설계 = 서버가 "구조화된 맥락"만 반환하고 호스트 LLM이 채팅 턴에서 후보를 작성. 완성된 텍스트를 tool이 직접 반환해야 하면 thick 서버(서버가 Claude API 직접 호출, 자체 API키 필요).
- **H3 (도메인)**: 현대 LLM은 문법적 존댓말은 이미 해결. 실패는 사회적 보정에서 발생 — 주체/객체/상대 높임 축의 상호일치, 교수(하십시오체·경어 강함) vs 상사(회사문화 따라 해요체~하십시오체 편차), 완곡한 거절, 이모티콘 적정성. 관계유형·조직문화·상황유형을 **명시적 입력**으로 받아야 함.

## Evidence Against / Missing Evidence
- **H1**: MCP 서버는 지속적/프로그래매틱 접근이 필요 없음 — 사용자가 스스로 관련 메시지를 **복사-붙여넣기**하면 ToS 충돌 0, 리버스엔지니어링 0. 사용 상황(가끔 고위험 답장)에 충분. (미확인: Kakao에 비공개 파트너 등급 읽기 스코프가 있는지 — 공개 문서엔 없음. PC 클라이언트 로컬 SQLite 로그 파싱 가능성 — 커뮤니티 지식, 이번 세션 미검증.)
- **H2**: 호스트가 `outputSchema`를 실제로 "3개 후보" UX로 반영할지는 클라이언트별로 불확실 → 프로토타입 검증 필요. Thick 서버는 품질/포맷 완전 제어 가능하나 API키·비용·지연 추가.
- **H3**: 유창성/화용론은 깔끔히 분리되지 않음(격식체 장르관습·번역투 stiffness는 스타일 문제). Cold-start에서 특정 상대의 기대 레지스터를 추론할 방법 없음 → 온보딩(상대별 프로필) 필요.

## Per-Lane Critical Unknowns
- **Lane 1 (데이터 접근)**: MVP에서 대화 내용을 어떤 방식으로 입력받을 것인가? (수동 복붙 / 클립보드 감시 / OCR / 접근성 자동화 — 리스크 대비 편의 트레이드오프)
- **Lane 2 (아키텍처)**: 서버가 "구조화된 맥락"만 반환(thin, API키 불필요)할 것인가, 아니면 서버가 Claude API를 직접 호출해 **완성된 답변 후보**를 반환(thick, 자체 키)할 것인가?
- **Lane 3 (도메인)**: 상대별 기대 격식(하십시오체 vs 해요체, 교수/상사/임원)을 어떻게 확보하나 — 상대별 프로필 온보딩인가, 대화이력 마이닝인가, 매 호출 명시 입력인가?

## Most Likely Explanation
이것은 버그가 아니라 그린필드 설계이며, 프로젝트 형태를 결정짓는 3대 축이 명확히 드러남: **(1) 카톡 데이터 입력 경로(가장 큰 리스크·현실적으로 수동 복붙 권장), (2) thin vs thick 서버, (3) 관계/상황 컨텍스트를 명시 입력으로 받는 스키마 설계.** 이 세 가지가 확정되면 나머지 구현은 표준적임.

## Critical Unknown
가장 우선 해소해야 할 단일 사실: **MVP의 대화 입력 방식** — 이것이 서버의 형태(thin/thick), 대상 플랫폼(PC/모바일), ToS 리스크, UX 전체를 좌우함.

## Recommended Discriminating Probe
"사용자가 답장을 추천받는 순간, 손이 어디에 있고 화면에 무엇이 떠 있는가?"를 확정 — 카톡 화면을 보며 수동으로 몇 메시지를 복사해 붙여넣을 의향이 있는지 vs 완전 자동(무입력)을 원하는지. 이 한 가지가 데이터 접근·아키텍처·플랫폼을 동시에 collapse시킴.

## Recommended MVP Direction (합의 전 초안)
- **데이터 접근**: 수동 복붙(+선택적 클립보드 감시)으로 시작 — ToS/정지 리스크 0, 구현 단순.
- **아키텍처**: 우선 thin (구조화 맥락 반환 + 호스트 LLM 생성) 또는 thick 중 택1. 사용자가 Claude Desktop 등에서 쓰면 thin이 키·비용 없이 동작.
- **스키마**: `recommend_replies(conversation, relationship, situation, tone, candidate_count)` → 전략 라벨 붙은 3~4개 후보(정석형/대안제시형/간결형/페르소나형) + 근거.
