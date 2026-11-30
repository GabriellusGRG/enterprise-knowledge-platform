FROM postgres:17.12-alpine@sha256:f9cf3e1f0066f0eb0c48707d864f0ac5941e9ff454a072077d97a4d278d07d73 AS postgres-lab
# The upstream entrypoint calls gosu only to switch to the postgres user.
RUN apk upgrade --no-cache \
    && apk add --no-cache su-exec \
    && rm /usr/local/bin/gosu
RUN ln -s "$(command -v su-exec)" /usr/local/bin/gosu \
    && test "$(gosu postgres id -un)" = postgres

FROM ghcr.io/astral-sh/uv:0.13.10@sha256:a3ea1357342c1a4bf9a0c53a3deb1b55379aefa037338d8113d5771efa01774f AS uv
FROM python:3.13.18-slim-trixie@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7
RUN apt-get update \
    && apt-get install -y --no-install-recommends postgresql-client-17 \
    && apt-get install -y --only-upgrade libzstd1 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --uid 10001 --create-home ekp
WORKDIR /app
ENV UV_PROJECT_ENVIRONMENT=/opt/venv UV_NO_CACHE=1 PATH="/opt/venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1
COPY pyproject.toml uv.lock ./
RUN --mount=type=bind,from=uv,source=/uv,target=/usr/local/bin/uv \
    uv sync --locked --no-install-project --no-default-groups --group test \
    && /usr/local/bin/python -m pip uninstall --yes pip
COPY ekp ekp
COPY migrations migrations
COPY demo/index.html demo/index.html
COPY demo/assets/app.js demo/assets/styles.css demo/assets/
COPY tests tests
RUN chmod -R a+rX /app
USER ekp
