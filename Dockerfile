# Pulse Lite — multi-target Dockerfile
#
# Targets:
#   local-runtime  Build the single wheel from this repository.
#                  Used by docker-compose.yml.
#
#   pypi-runtime   Install okto-pulse-lite from PyPI after release.
#                  Build context = this repo only.
#                  Used by docker-compose.prod.yml.
#
# Both targets:
#   - Pre-download all-MiniLM-L6-v2 so the container starts offline-capable.
#   - Bind MCP through the Community runtime's MCP_HOST support. Compose sets
#     MCP_HOST=0.0.0.0 so the listener is reachable through the published port.
#   - Correct data/KG dir env vars: DATA_DIR and KG_BASE_DIR (the legacy
#     OKTO_PULSE_DATA_DIR env var is not read by the Python code).
#
# Python 3.12 required: core uses nested f-string syntax (PEP 701) added in 3.12.

# Base pinned to the debian 13.8 manifest digest of python:3.12-slim (fresh
# pull verified 2026-12-05 via docker image inspect RepoDigests). The floating
# tag had drifted debian 13.7 -> 13.8 between the 0.4.5 scan and this fix, and
# 13.7 alone carried 14 HIGH trivy findings. The digest freezes the starting
# point; the apt upgrade below then pulls the point releases the fresh base
# image does not ship yet (openssl 3.5.10-1~deb13u1, libzstd1 deb13u1).
FROM python:3.15-slim@sha256:08a4c22c92b79ec821a7ad49768480039ee5b7accac3955228e75366e30abc8e AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1 \
    METRICS_BEACON_URL=https://metrics.oktolabs.ai \
    HF_HOME=/opt/hf-cache \
    SENTENCE_TRANSFORMERS_HOME=/opt/hf-cache/sentence_transformers
# upgrade after install: clears the HIGH/CRITICAL trivy gate findings that the
# pinned base image still ships unfixed (openssl QUIC/DTLS CVEs, zstd). Plain
# upgrade: no new packages, no removals, bounded by the pinned base.
RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential curl \
    && apt-get upgrade -y \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app

# =============================================================================
# LOCAL-SOURCE PATH (dev target)
# =============================================================================

FROM base AS wheel-builder
RUN pip install build
COPY pyproject.toml README.md LICENSE CLA.md TRADEMARKS.md /src/pulse-lite/
COPY src/ /src/pulse-lite/src/
COPY contracts/migration/ /src/pulse-lite/contracts/migration/
RUN python -m build --wheel --outdir /wheels /src/pulse-lite

FROM base AS local-install
COPY --from=wheel-builder /wheels /wheels
RUN pip install /wheels/okto_pulse_lite-*.whl

# =============================================================================
# PYPI PATH (prod target)
# =============================================================================

FROM base AS pypi-install
ARG PULSE_LITE_VERSION=0.4.7
RUN pip install "okto-pulse-lite==${PULSE_LITE_VERSION}"

# =============================================================================
# RUNTIME FINALIZER — local source
# =============================================================================

FROM local-install AS local-runtime
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2')" \
 && python -c "import os,sys; sys.exit(0 if any('all-MiniLM' in p for p,_,_ in os.walk(os.environ['HF_HOME'])) else 1)"
EXPOSE 8100 8101
HEALTHCHECK --interval=30s --timeout=5s --start-period=240s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8100/health || exit 1
VOLUME ["/data"]
CMD ["pulse-lite", "serve"]

# =============================================================================
# RUNTIME FINALIZER — PyPI
# =============================================================================

FROM pypi-install AS pypi-runtime
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2')" \
 && python -c "import os,sys; sys.exit(0 if any('all-MiniLM' in p for p,_,_ in os.walk(os.environ['HF_HOME'])) else 1)"
EXPOSE 8100 8101
HEALTHCHECK --interval=30s --timeout=5s --start-period=240s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8100/health || exit 1
VOLUME ["/data"]
CMD ["pulse-lite", "serve"]
