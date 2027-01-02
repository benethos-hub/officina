# The image of the server. build.sh builds it, with the root of the repository as the
# context.

FROM ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f AS uv

# The environment with the server and what it needs, as the lock file names it.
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
        --package benethos-officina-server

# The pages of the web interface, with the packages that their lock file names.
FROM node:26.15.1-trixie-slim@sha256:a74d637856659a6f5bb7e8e815a0c9c0be1901711ae0d0279c1e8a53e8d0c27e AS pages

WORKDIR /src/packages/frontend

COPY packages/frontend/package.json packages/frontend/package-lock.json ./
# No package runs a script of its own here.
RUN npm ci --ignore-scripts --no-audit --no-fund
# The icon lies with the pictures of the repository.
COPY assets/brand/icon.svg /src/assets/brand/
COPY packages/frontend ./
RUN npm run build

# What runs. No source, no uv, no Node and no tool of a build.
FROM python:3.15.3-slim-trixie@sha256:0f67aa500f18586fe4e9bb124c4431661e28e5254fddab76027fc8b8fc751b8a

RUN useradd --uid 10001 --create-home officina

COPY --from=build /opt/venv /opt/venv
# The built pages alone. The server hands them out at its own address.
COPY --from=pages /src/packages/frontend/dist /app/pages
# The agent types, workflows, checks and skills. A mount can take their place.
COPY config /app/config

# Inside a container the server has to listen on every address, or no published port
# reaches it. It then asks for OFFICINA_SERVER_PUBLIC_ADDRESS, which has no default.
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    OFFICINA_SERVER_CONFIG_FOLDER=/app/config \
    OFFICINA_SERVER_PAGES_FOLDER=/app/pages \
    OFFICINA_SERVER_HOST=0.0.0.0

WORKDIR /app
USER 10001

EXPOSE 8400

# The request for the session needs no sign-in and reads the database.
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --start-interval=2s --retries=3 \
    CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/api/session' % os.environ.get('OFFICINA_SERVER_PORT', '8400'), timeout=4)"]

ENTRYPOINT ["benethos-officina-server"]
CMD ["serve"]
