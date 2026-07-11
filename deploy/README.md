# 배포 재현 절차 (신규 VM 기준)

`docker compose up` 만으로 공개 HTTPS 커넥터 URL이 준비되는지(AC11)를 새 VM에서
그대로 재현하기 위한 단계별 절차입니다.

## 1. 사전 준비

- Docker Engine + Docker Compose v2 가 설치된 Linux VM (또는 로컬 macOS/Linux + Docker
  Desktop). `docker --version`, `docker compose version` 확인.
- 공인 IP를 가진 VM, 인바운드 80/443 포트가 방화벽에서 열려 있을 것.
- 도메인 하나와, 그 도메인의 **A 레코드가 이 VM의 공인 IP를 가리키도록** DNS 설정
  (Caddy 자동 TLS 발급에 필요 — Let's Encrypt HTTP-01 챌린지가 80번 포트로 검증합니다).
  - 공인 IP를 열고 싶지 않다면 [`cloudflare-tunnel.md`](cloudflare-tunnel.md) 대안 참고.

## 2. 저장소 준비

```bash
git clone <repo-url> seonbi-talk
cd seonbi-talk
cp .env.example .env
```

`.env` 를 열어 최소한 아래 값을 채웁니다:

```bash
PUBLIC_URL=https://<your-domain>          # 1번의 도메인
CADDY_EMAIL=<your-email>                  # ACME 알림용
JWT_SECRET=$(openssl rand -hex 32)        # 무작위 값으로 교체
OAUTH_USER_ID=<login-id>
OAUTH_PASSWORD_HASH=<bcrypt-hash>         # 아래 명령으로 생성
```

bcrypt 해시 생성(로컬에서, uv 설치되어 있다면):

```bash
uv run --with bcrypt python -c \
  "import bcrypt; print(bcrypt.hashpw(b'YOUR_PASSWORD', bcrypt.gensalt()).decode())"
```

**중요**: 생성된 해시를 `.env` 에 붙여넣을 때 `$` 문자를 **모두 `$$` 로 이스케이프**하세요
(`$2b$12$abc...` → `$$2b$$12$$abc...`). docker compose 가 `.env` 값도 변수 치환
대상으로 다시 스캔하기 때문에, 이스케이프하지 않으면 해시가 깨집니다(`.env.example`
에도 동일 경고가 있습니다).

## 3. 기동

```bash
docker compose up -d --build
```

첫 기동 시 Caddy 가 도메인에 대해 자동으로 Let's Encrypt 인증서를 발급합니다(수 초~
수십 초 소요). 로그로 확인:

```bash
docker compose logs -f caddy   # "certificate obtained successfully" 확인
docker compose logs -f app     # "Uvicorn running on http://0.0.0.0:8000"
```

## 4. 검증

```bash
# OAuth 메타데이터 엔드포인트
curl https://<your-domain>/.well-known/oauth-authorization-server

# 무저장 원칙 실증 검증(카나리 토큰) — scripts/canary_test.py 참고
uv run python scripts/canary_test.py \
  --base-url https://<your-domain> \
  --oauth-user-id <login-id> --oauth-password '<plaintext-password>'
```

`[canary] 결과: PASS` 가 나오면 대화 내용이 컨테이너 파일시스템/로그 어디에도
남지 않았음을 실제로 확인한 것입니다.

## 5. Claude 앱에 커넥터 등록

[`../docs/e2e-checklist.md`](../docs/e2e-checklist.md) 참고 — 이 단계는 사용자가
Claude 웹/데스크톱/모바일 UI에서 직접 수행해야 합니다(자동화 불가).

## 6. 정리(테스트 환경을 내릴 때)

```bash
docker compose down -v   # -v 는 Caddy TLS 인증서 볼륨까지 제거(재발급 필요해짐)
```

## 컨테이너 하드닝 요약

- `app`: `read_only: true`, `tmpfs: /tmp`, 볼륨 마운트 없음, non-root(uid/gid 10001),
  `cap_drop: ALL`, `no-new-privileges`.
- `caddy`: TLS 인증서/ACME 계정만 볼륨(`caddy_data`/`caddy_config`)에 저장 — 사용자
  대화 콘텐츠와 무관하므로 무저장 원칙 대상이 아닙니다.
- 로그: `app`/`caddy` 모두 메타데이터만 stdout 에 기록(대화 내용 없음, app 기동 시
  자동 활성화) — `src/seonbi_talk/logging_config.py`, `deploy/Caddyfile` 참고.

> ⚠️ **경고 — `app` 서비스에 절대 `ports:`(호스트 포트 게시)를 추가하지 마세요.**
> FastMCP 의 DNS-rebinding 방지는 바인딩 주소가 아니라 요청의 **Host 헤더**만
> 검사하며, Caddy 가 이를 `localhost:8000` 으로 재작성해 통과시켜 줍니다(위
> `compose.yaml` 상단 주석·`deploy/Caddyfile` 참고). 즉 이 보호는 "Caddy 를 거치지
> 않고는 `app`에 도달할 수 없다"는 **네트워크 격리**(`compose.yaml` 의 `expose:
> ["8000"]`)에 전적으로 의존합니다. `app` 서비스에 `ports:` 로 8000번을 직접
> 게시하면 Caddy 의 Host 재작성을 우회하는 경로가 열려 DNS-rebinding 방지가
> 무력화됩니다 — `expose` 만 사용하고 `ports:` 는 `caddy` 서비스에만 두세요.
