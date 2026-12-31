ARG PAIR_VERSION=1.2.0
ARG PAIR_SHA256=400df1657e4618315019002fd67200b854b645fea1cdef97ce2a2a4e6121562b

FROM python:3.12-slim@sha256:4840d514c583a4d3d8cad3940e68dee6f0f6f3635c12fcd0a3d74c21a5b93a54 AS download
ARG TARGETARCH
ARG PAIR_VERSION
ARG PAIR_SHA256
COPY container/fetch.py /fetch.py
RUN test "$TARGETARCH" = amd64 && python3 /fetch.py "$PAIR_VERSION" "$PAIR_SHA256" /bundle

FROM python:3.12-slim@sha256:4840d514c583a4d3d8cad3940e68dee6f0f6f3635c12fcd0a3d74c21a5b93a54
# Inference libraries and the tools used by PAIR's llmster installer and lifecycle.
RUN apt-get update && apt-get install -y --no-install-recommends curl libatomic1 libgomp1 procps \
    && rm -rf /var/lib/apt/lists/*
ARG NVPAIR_VERSION=1.2.0-alpha4
ARG PAIR_VERSION
LABEL org.opencontainers.image.version="${NVPAIR_VERSION}" \
      org.opencontainers.image.source="https://github.com/ggee/nvpair-container"
WORKDIR /app
COPY --from=download /bundle/ /app/
COPY container/supervisor.py container/admin.py container/entrypoint.py container/dashboard.py /app/
COPY container/web/ /app/web/
RUN python3 -c 'from html import escape; from os import environ; from pathlib import Path; \
    page = Path("/app/web/index.html"); \
    version = "PAIR {} · Container {}".format(environ["PAIR_VERSION"], environ["NVPAIR_VERSION"]); \
    page.write_text(page.read_text().replace("<!-- build version -->", escape(version)), encoding="utf-8")'
COPY third-party/ /usr/share/licenses/nvpair/
COPY LICENSE /usr/share/licenses/nvpair/LICENSE
RUN chmod 0755 /app/nvpair-* /app/inference-dispatcher
ENV HOME=/state XDG_CONFIG_HOME=/state/config PYTHONUNBUFFERED=1
USER 0:0
HEALTHCHECK --interval=30s --timeout=25s --start-period=90s --retries=3 \
  CMD ["python3", "/app/entrypoint.py", "python3", "/app/supervisor.py", "--health"]
STOPSIGNAL SIGTERM
ENTRYPOINT ["python3", "/app/entrypoint.py"]
