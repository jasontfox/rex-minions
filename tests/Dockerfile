FROM debian:bookworm-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends python3 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 rex \
    && useradd --uid 10001 --gid 10001 --home-dir /data/home --shell /bin/sh rex

COPY --chmod=0755 rex /usr/local/bin/rex
ENV HOME=/data/home CODEX_HOME=/data/home/.codex
WORKDIR /data
USER 10001:10001
ENTRYPOINT ["/usr/local/bin/rex"]
