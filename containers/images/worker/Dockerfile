# The image of the worker. build.sh builds it, with the root of the repository as the
# context.

FROM ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f AS uv

# The environment with the worker and what it needs, as the lock file names it.
FROM python:3.15.3-slim-trixie@sha256:0f67aa500f18586fe4e9bb124c4431661e28e5254fddab76027fc8b8fc751b8a AS build

COPY --from=uv /uv /usr/local/bin/uv

# uv uses the Python of the image and fetches none. The packages are copied into the
# environment and not linked, so that the environment stands on its own.
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv

WORKDIR /src

# The lock file is read for the whole workspace, so every package of it is needed.
COPY pyproject.toml uv.lock ./
COPY packages/client packages/client
COPY packages/common packages/common
COPY packages/server packages/server
COPY packages/worker packages/worker
RUN uv sync --frozen --no-dev --no-editable --no-cache \
        --package benethos-officina-worker

# What runs. No source, no uv and no tool of the build.
FROM python:3.15.3-slim-trixie@sha256:0f67aa500f18586fe4e9bb124c4431661e28e5254fddab76027fc8b8fc751b8a

# Git keeps the repositories and the copies in which agents work. The worker asks for
# folders that are there. Those below /data belong to its user, so a new volume that is
# mounted on /data has them and can be written.
RUN apt-get update \
    && apt-get install --yes --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --uid 10001 --create-home officina \
    && mkdir -p /data/repositories /data/copies \
    && chown -R officina:officina /data

COPY --from=build /opt/venv /opt/venv

ENV PATH=/opt/venv/bin:$PATH \
    PYTHONUNBUFFERED=1

WORKDIR /data
USER 10001

ENTRYPOINT ["benethos-officina-worker"]
CMD ["work"]
