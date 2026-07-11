"""복붙 안전(paste-safety) 패턴 SSOT — ID·심각도·정규식·설명·예시를 한 곳에 정의.

lint.py 와 테스트 픽스처가 모두 이 모듈을 단일 소스로 소비한다 (계획서 im-not-ai 교훈 #1).

심각도 계층 (계획서 #2):
  S1 — 전송 시 참사: 메타질문/제안, 플레이스홀더, AI 자기언급 → safe=False 강제.
  S2 — 프레이밍/라벨 혼입, 마크다운 서식, 복수 후보 혼입 → safe=False, 자동 클리닝 시도.
  S3 — 경어법 일관성, AI 관용구 → soft-warning, safe 판정에는 영향 없음.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

Severity = Literal["S1", "S2", "S3"]


@dataclass(frozen=True)
class PatternSpec:
    id: str
    severity: Severity
    regex: re.Pattern[str]
    description: str
    reason: str
    examples: tuple[str, ...] = ()


PASTE_SAFETY_PATTERNS: tuple[PatternSpec, ...] = (
    PatternSpec(
        id="meta_question",
        severity="S1",
        regex=re.compile(
            r"(톤|스타일|버전|분위기|말투)[^.!?\n]{0,12}(바꿔|바꾸어|변경|수정)[^.!?\n]{0,12}"
            r"(드릴까요|드려도\s?될까요|드릴게요)"
            r"|다시\s?(써|작성해)[^.!?\n]{0,12}드릴까요"
            r"|원하시는\s?(톤|스타일|버전|분위기)[^.!?\n]{0,20}(있으신가요|알려주시면)"
            r"|어떤\s?(톤|스타일|버전)[^.!?\n]{0,15}(으로\s?)?(할까요|해드릴까요)"
        ),
        description="AI가 사용자에게 되묻는 메타 질문/제안 (본문에 섞이면 그대로 전송되어 참사)",
        reason="수신자(상사/교수)에게 전송되면 AI 도구 사용 흔적이 그대로 노출된다.",
        examples=(
            "혹시 제가 지금 톤을 조금 더 부드럽게 바꿔드릴까요?",
            "다른 버전으로 다시 써드릴까요?",
            "원하시는 스타일이 있으신가요?",
        ),
    ),
    PatternSpec(
        id="placeholder",
        severity="S1",
        regex=re.compile(r"\[[^\[\]\n]{1,20}\]|\([^()\n]{0,20}(?:에\s?맞게|수정)[^()\n]{0,10}\)"),
        description="채워 넣어야 할 플레이스홀더가 본문에 그대로 남음",
        reason="치환되지 않은 플레이스홀더가 그대로 전송되면 명백한 실수로 보인다.",
        examples=(
            "[이름]께 안부 전해주세요.",
            "[교수님 성함] 교수님께 감사드립니다.",
            "(상황에 맞게 수정)",
        ),
    ),
    PatternSpec(
        id="ai_self_reference",
        severity="S1",
        regex=re.compile(
            r"AI로서|AI답게|인공지능으로서|챗봇으로서|생성해\s?드렸습니다|초안을\s?작성해\s?드렸습니다"
        ),
        description="AI 자기지칭이 본문에 섞임",
        reason="AI가 생성했다는 사실이 상대에게 노출되어 신뢰를 해친다.",
        examples=("AI로서 최선을 다해 답변을 작성했습니다.", "요청하신 초안을 작성해 드렸습니다."),
    ),
    PatternSpec(
        id="framing",
        severity="S2",
        regex=re.compile(
            r"(?:^|\n)\s*(?:다음은|아래는|이렇게\s?보내보세요|추천\s?답변\s*[:：]|옵션\s*\d"
            r"|[1-3]안\s*[:：]|정석형\s*[:：]|대안제시형\s*[:：]|간결형\s*[:：]|페르소나형\s*[:：])"
        ),
        description="답변 앞뒤에 라벨·설명 문구가 혼입",
        reason="'다음은/추천 답변:' 같은 프레이밍 문구는 메시지 본문이 아니다.",
        examples=("다음은 추천 답변입니다:\n감사합니다.", "정석형: 네, 알겠습니다."),
    ),
    PatternSpec(
        id="markdown",
        severity="S2",
        regex=re.compile(
            r"\*\*[^*\n]+\*\*"
            r"|(?:^|\n)\s{0,3}#{1,6}\s"
            r"|(?:^|\n)\s{0,3}[-*+]\s"
            r"|(?:^|\n)>\s"
            r'|^"[^"\n]+"$'
        ),
        description="마크다운 서식 잔여물 (굵게, 헤더, 리스트, 인용, 감싼 따옴표)",
        reason="카톡은 마크다운을 렌더링하지 않아 별표·해시가 그대로 텍스트로 전송된다.",
        examples=("**중요**: 확인 부탁드립니다.", "- 첫째 사항\n- 둘째 사항", "> 인용문입니다"),
    ),
    PatternSpec(
        id="ai_cliche",
        severity="S3",
        regex=re.compile(
            r"결론적으로|요약하자면|말씀드리자면|다름이\s?아니라|이러한\s?맥락에서|정리해\s?보자면"
        ),
        description="AI 관용구 — 사람이 카톡에서 잘 쓰지 않는 정형화된 표현",
        reason="'AI가 쓴 티'가 나는 상투구는 자연스러움을 해친다 (소프트 품질 목표).",
        examples=("결론적으로 금요일까지는 어렵습니다.", "요약하자면 다음 주 화요일이 좋습니다."),
    ),
)

# 복수 후보 혼입(multi_candidate) 은 단일 정규식이 아니라 "번호 매긴 줄이 2개 이상"인지
# 개수 기반으로 판정하므로 lint.py 에서 별도 처리한다. 카운팅에 쓰는 줄 패턴만 공유.
NUMBERED_LINE_RE = re.compile(r"(?:^|\n)\s*[1-3][.\)]\s+\S")

# 경어법 일관성(register) 판정용 종결어미 사전 — 정규식 기반 근사, 형태소 분석기 미사용.
# 한글은 받침(batchim)이 음절 블록에 이미 결합된 상태로 저장되므로("드립니다"의 "립" =
# ㄹ+ㅣ+ㅂ 조합 음절 하나) "ㅂ니다"처럼 분리된 자모를 리터럴로 찾는 방식은 매치되지 않는다.
# 따라서 음절 단위로 끝나는 공통 어미("니다"/"니까"/"십시오" vs "요"/"죠")를 기준으로 근사한다.
HASIPSIO_ENDING_RE = re.compile(r"(?:니다|니까|십시오)[.!?]?\s*$")
HAEYO_ENDING_RE = re.compile(r"(?:죠|요)[.!?]?\s*$")

# 문장 분리용 — 마침표/느낌표/물음표/줄바꿈 기준 (형태소 분석 없이 근사).
SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n+")
