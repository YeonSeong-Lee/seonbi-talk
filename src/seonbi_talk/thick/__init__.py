"""thick 모드 — ANTHROPIC_API_KEY 존재 시에만 활성화되는 옵션 기능.

thin(가이던스 반환)과 달리 thick 은 서버가 Claude API 를 직접 호출해 완성된
candidates 를 생성한다. 생성 후 반드시 paste-safety lint 를 통과해야 하며,
위반 시 최대 2회 재생성한다.
"""
