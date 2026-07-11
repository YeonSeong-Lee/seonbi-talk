# syntax=docker/dockerfile:1
# multi-stage 빌드: builder 에서 uv 로 의존성/패키지를 설치하고,
# runtime 은 non-root + read-only rootfs 로 동작 가능한 최소 이미지만 담는다.

FROM python:3.12-slim AS builder

COPY --from=ghcr.io/astral-sh/uv:0.9.3 /uv /uvx /bin/

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never

# 의존성만 먼저 설치해 레이어 캐시를 최대한 재사용한다.
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-install-project --no-dev

COPY src ./src
COPY README.md ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev

FROM python:3.12-slim AS runtime

# 고정 UID/GID의 non-root 사용자. 홈 디렉터리를 만들지 않아 read-only rootfs 에서도
# 문제 없이 기동한다 (필요한 쓰기는 compose.yaml 의 tmpfs /tmp 로만 허용).
RUN groupadd --system --gid 10001 seonbi \
    && useradd --system --uid 10001 --gid seonbi --no-create-home --home-dir /nonexistent seonbi

WORKDIR /app
COPY --from=builder --chown=seonbi:seonbi /app/.venv ./.venv
COPY --from=builder --chown=seonbi:seonbi /app/src ./src
COPY --from=builder --chown=seonbi:seonbi /app/pyproject.toml /app/README.md ./

ENV PATH="/app/.venv/bin:${PATH}" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    SEONBI_TALK_HOST=0.0.0.0 \
    SEONBI_TALK_PORT=8000 \
    AUTH_MODE=oauth

USER seonbi
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
    CMD ["python", "-c", "import socket; socket.create_connection(('127.0.0.1', 8000), timeout=3).close()"]

# 프로덕션 진입점: OAuth(무상태 JWT) + MCP 를 한 앱으로 결합(src/seonbi_talk/app.py).
# server.py 의 run_stdio()/run_http() 는 로컬 개발용으로 별도 유지되며 이 이미지에서는
# 쓰지 않는다.
CMD ["python", "-m", "seonbi_talk.app"]
