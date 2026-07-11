# 대안 배포: Cloudflare Tunnel

기본 배포(`compose.yaml`)는 서버가 공인 IP를 갖고 도메인 A레코드를 그 IP로
가리키는 것을 전제로 Caddy 자동 TLS를 씁니다. 공인 IP를 열고 싶지 않거나
(가정용 회선/NAT 뒤, 방화벽 정책상 인바운드 차단 등) 별도 리버스 프록시
운영 없이 Cloudflare 계정만으로 처리하고 싶다면 `caddy` 서비스를
`cloudflared` 사이드카로 교체할 수 있습니다.

`app`(src/seonbi_talk/app.py) 은 0.0.0.0:8000 에 바인딩하므로 일반 compose
브리지 네트워크에서 서비스명 `app:8000` 으로 그대로 접속하면 됩니다 — Caddy
구성과 마찬가지로 app 컨테이너는 전혀 수정하지 않습니다.

## compose.yaml 변경 예시

`caddy` 서비스를 아래로 교체하고 `ports:`(80/443 게시)는 제거합니다
(Cloudflare Tunnel은 아웃바운드 연결만 사용하므로 인바운드 포트 게시가
필요 없습니다):

```yaml
services:
  app:
    # 그대로 유지 (expose: ["8000"] 로 충분, ports: 불필요)
    ...

  cloudflared:
    image: cloudflare/cloudflared:latest
    restart: unless-stopped
    depends_on:
      - app
    command: tunnel run
    environment:
      TUNNEL_TOKEN: ${CLOUDFLARE_TUNNEL_TOKEN:?CLOUDFLARE_TUNNEL_TOKEN 이 설정되지 않았습니다}
```

## 사전 준비 (Cloudflare Zero Trust 대시보드)

1. Zero Trust → Networks → Tunnels 에서 새 터널 생성, 토큰을 `.env` 의
   `CLOUDFLARE_TUNNEL_TOKEN` 에 저장.
2. Public Hostname 규칙 추가: 서비스 URL을 `http://app:8000` 으로 지정(같은
   compose 네트워크의 서비스명으로 접속).
   **HTTP Host Header** 를 `localhost:8000` 으로 재작성하도록 설정하세요 —
   FastMCP 가 (host 기본값 127.0.0.1 로 생성되어) DNS-rebinding 방지로 Host
   헤더를 `127.0.0.1`/`localhost` 로만 허용하기 때문입니다(Caddyfile의
   `header_up Host` 재작성과 동일한 이유).
3. `PUBLIC_URL` 은 Cloudflare 가 발급한 호스트명(예:
   `https://seonbi.example.com`)으로 설정합니다 — OAuth 메타데이터의
   issuer/redirect 검증에 쓰입니다.

## 트레이드오프

| | Caddy(기본) | Cloudflare Tunnel |
|---|---|---|
| 공인 IP/인바운드 포트 필요 | 예 | 아니오 (아웃바운드만) |
| TLS 인증서 관리 | Caddy 자동(Let's Encrypt) | Cloudflare 관리 |
| 의존성 | 도메인 A레코드 | Cloudflare 계정 + 터널 토큰 |
| 무저장 원칙 영향 | 없음(TLS 인증서 볼륨만 사용) | 없음(cloudflared 는 상태 없음) |

두 방식 모두 app 컨테이너는 read-only rootfs·비루트·볼륨 없음 그대로
유지됩니다.
