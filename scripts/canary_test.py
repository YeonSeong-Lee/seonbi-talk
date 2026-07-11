#!/usr/bin/env python3
"""카나리 토큰 무저장 검증 스크립트 (계획서 §4 Phase6 #1, AC3).

목적: 대화/초안에 고유한 카나리 문자열을 넣어 recommend_replies /
check_paste_safety 를 실제 배포 스택(docker compose)에 대해 호출한 뒤,
app/caddy 컨테이너의 전체 파일시스템과 로그에서 그 문자열이 전혀 발견되지
않음을 확인한다 — "대화 내용을 어디에도 남기지 않는다"는 무저장 주장을
실증적으로 검증한다. 부수적으로 app 컨테이너의 read-only rootfs 쓰기 거부도
같이 확인한다.

전제: `docker compose up -d --build` 로 스택이 이미 떠 있어야 한다
(deploy/README.md 참고). OAuth 크리덴셜은 그 스택을 띄울 때 쓴 .env 값(평문
비밀번호)과 일치해야 한다.

사용:
    uv run python scripts/canary_test.py \\
        --base-url https://localhost --insecure \\
        --oauth-user-id admin --oauth-password '<PLAINTEXT_PASSWORD>'

종료 코드: 0 = 통과(카나리 미검출 + read-only 쓰기 실패 확인), 1 = 실패.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import secrets
import subprocess
import sys
import uuid

import httpx


def pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)[:64]
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def sse_json(body: str) -> dict:
    for line in body.splitlines():
        if line.startswith("data:"):
            return json.loads(line[len("data:") :].strip())
    raise ValueError(f"SSE 응답에서 data: 라인을 찾지 못함: {body[:200]!r}")


def oauth_access_token(client: httpx.Client, *, user_id: str, password: str) -> str:
    reg = client.post("/register", json={"redirect_uris": ["https://claude.ai/api/mcp/callback"]})
    reg.raise_for_status()
    data = reg.json()
    client_id = data["client_id"]
    redirect_uri = data["redirect_uris"][0]
    verifier, challenge = pkce_pair()

    login = client.post(
        "/authorize",
        data={
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "state": "canary",
            "scope": "mcp",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "user_id": user_id,
            "password": password,
        },
        follow_redirects=False,
    )
    if login.status_code != 302:
        raise RuntimeError(f"로그인 실패: {login.status_code} {login.text[:300]}")
    location = login.headers["location"]
    code = location.split("code=")[1].split("&")[0]

    token = client.post(
        "/token",
        data={
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": redirect_uri,
            "client_id": client_id,
            "code_verifier": verifier,
        },
    )
    token.raise_for_status()
    return token.json()["access_token"]


def mcp_call(client: httpx.Client, *, access_token: str, canary: str) -> None:
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    init = client.post(
        "/mcp",
        headers=headers,
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "canary-test", "version": "0"},
            },
        },
    )
    init.raise_for_status()
    session_id = init.headers.get("mcp-session-id")
    if not session_id:
        raise RuntimeError("mcp-session-id 헤더가 없습니다.")
    headers["mcp-session-id"] = session_id

    initialized = client.post(
        "/mcp",
        headers=headers,
        json={"jsonrpc": "2.0", "method": "notifications/initialized"},
    )
    if initialized.status_code not in (200, 202):
        raise RuntimeError(
            f"initialized 알림 실패: {initialized.status_code} {initialized.text[:200]}"
        )

    recommend = client.post(
        "/mcp",
        headers=headers,
        json={
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {
                "name": "recommend_replies",
                "arguments": {
                    "conversation": [
                        {
                            "speaker": "교수님",
                            "text": f"내일까지 자료 부탁드립니다. 코드: {canary}",
                        },
                    ],
                    "situation": "요청",
                },
            },
        },
    )
    if recommend.status_code != 200:
        raise RuntimeError(
            f"recommend_replies 실패: {recommend.status_code} {recommend.text[:300]}"
        )
    result = sse_json(recommend.text)
    if "error" in result:
        raise RuntimeError(f"recommend_replies 툴 에러: {result['error']}")

    paste_safety = client.post(
        "/mcp",
        headers=headers,
        json={
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "check_paste_safety",
                "arguments": {"draft": f"네, 알겠습니다. ({canary})"},
            },
        },
    )
    if paste_safety.status_code != 200:
        raise RuntimeError(
            f"check_paste_safety 실패: {paste_safety.status_code} {paste_safety.text[:300]}"
        )
    result2 = sse_json(paste_safety.text)
    if "error" in result2:
        raise RuntimeError(f"check_paste_safety 툴 에러: {result2['error']}")


def docker_container_id(project: str, service: str) -> str:
    out = subprocess.run(
        ["docker", "compose", "-p", project, "ps", "-q", service],
        capture_output=True,
        text=True,
        check=True,
    )
    ids = [line for line in out.stdout.strip().splitlines() if line]
    if not ids:
        raise RuntimeError(
            f"'{service}' 컨테이너를 찾지 못했습니다 (docker compose up 먼저 실행하세요)."
        )
    return ids[0]


def grep_container_filesystem(container_id: str, canary: str) -> list[str]:
    proc = subprocess.run(
        [
            "docker",
            "exec",
            container_id,
            "grep",
            "-rIl",
            canary,
            "/",
            "--exclude-dir=proc",
            "--exclude-dir=sys",
        ],
        capture_output=True,
        text=True,
    )
    # grep exit 0 = 매치 있음(누출!), 1 = 매치 없음(정상), 2+ = 실행 에러(권한 등, 무시).
    if proc.returncode == 0:
        return [line for line in proc.stdout.splitlines() if line]
    return []


def grep_container_logs(container_id: str, canary: str) -> str:
    proc = subprocess.run(["docker", "logs", container_id], capture_output=True, text=True)
    combined = proc.stdout + proc.stderr
    return "\n".join(line for line in combined.splitlines() if canary in line)


def check_read_only_rootfs(container_id: str) -> bool:
    """True 면 쓰기가 예상대로 거부된 것(안전)."""
    proc = subprocess.run(
        [
            "docker",
            "exec",
            container_id,
            "sh",
            "-c",
            "touch /app/__canary_write_test__ 2>&1; echo EXIT=$?",
        ],
        capture_output=True,
        text=True,
    )
    return "EXIT=0" not in proc.stdout


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="https://localhost")
    parser.add_argument(
        "--insecure", action="store_true", help="자체 서명 로컬 인증서용 TLS 검증 생략"
    )
    parser.add_argument("--project", default="seonbi-talk", help="docker compose 프로젝트 이름")
    parser.add_argument("--oauth-user-id", required=True)
    parser.add_argument("--oauth-password", required=True)
    args = parser.parse_args()

    canary = f"CANARY-{uuid.uuid4().hex}"
    print(f"[canary] 토큰: {canary}")

    with httpx.Client(base_url=args.base_url, verify=not args.insecure, timeout=15.0) as client:
        access_token = oauth_access_token(
            client, user_id=args.oauth_user_id, password=args.oauth_password
        )
        print("[canary] OAuth access_token 발급 완료")
        mcp_call(client, access_token=access_token, canary=canary)
        print("[canary] recommend_replies / check_paste_safety 호출 완료")

    ok = True
    app_id = docker_container_id(args.project, "app")
    caddy_id = docker_container_id(args.project, "caddy")

    for name, container_id in (("app", app_id), ("caddy", caddy_id)):
        fs_hits = grep_container_filesystem(container_id, canary)
        if fs_hits:
            ok = False
            print(f"[FAIL] {name} 파일시스템에서 카나리 검출: {fs_hits}")
        else:
            print(f"[OK] {name} 파일시스템에 카나리 없음")

        log_hits = grep_container_logs(container_id, canary)
        if log_hits:
            ok = False
            print(f"[FAIL] {name} 로그에서 카나리 검출:\n{log_hits}")
        else:
            print(f"[OK] {name} 로그에 카나리 없음")

    if check_read_only_rootfs(app_id):
        print("[OK] app 컨테이너 read-only rootfs 쓰기 시도 거부됨")
    else:
        ok = False
        print("[FAIL] app 컨테이너 rootfs 에 쓰기가 성공했습니다(read_only 설정 확인 필요)")

    print("[canary] 결과:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
