# syntax=docker/dockerfile:1
FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /srv/api

# Dependencies first, so the layer is reused when only code changes.
COPY requirements.lock ./
RUN pip install --no-cache-dir --require-hashes -r requirements.lock

# git clones the Terraform source for each request (disposable clone, step 5 of the MCP test loop).
RUN apt-get update \
 && apt-get install -y --no-install-recommends git \
 && rm -rf /var/lib/apt/lists/* \
 && git config --system --add safe.directory /srv/source \
 && git config --system --add safe.directory /srv/source/.git

# Non-root runtime user. The work folder is where disposable clones live (bind-mounted by compose).
# The ids are build arguments so a Linux host can match its own user for the ./work bind mount. Root is refused.
ARG APP_UID=10001
ARG APP_GID=10001
RUN test "$APP_UID" -ne 0 && test "$APP_GID" -ne 0 \
 && groupadd --non-unique --gid "$APP_GID" app \
 && useradd --non-unique --no-log-init --uid "$APP_UID" --gid "$APP_GID" --home-dir /srv/api --no-create-home app \
 && mkdir -p /var/lib/sbe/work /var/lib/sbe/work-platform \
 && chown app:app /var/lib/sbe/work /var/lib/sbe/work-platform

COPY app ./app
COPY migrations ./migrations
COPY alembic.ini ./
RUN chown -R app:app /srv/api
USER app

EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=3s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2).status == 200 else 1)"

# One worker on purpose: the in-process lock and the sweep loop assume a single API process (see decisions.md,
# Stage I). Do not raise this until the multi-process concurrency work in Stage I is done.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
