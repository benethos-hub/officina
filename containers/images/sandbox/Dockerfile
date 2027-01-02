# The image of the sandbox, in which the shell commands of an agent run. It holds Git,
# Python, uv and libraries for documents, tables and charts. build.sh builds it, with the
# root of the repository as the context.

FROM ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f AS uv

FROM python:3.15.3-slim-trixie@sha256:0f67aa500f18586fe4e9bb124c4431661e28e5254fddab76027fc8b8fc751b8a

# heif-thumbnailer opens photos in the format HEIC. The recommended packages stay out.
# One of them is an encoder under the GPL.
RUN apt-get update \
    && apt-get install --yes --no-install-recommends git heif-thumbnailer \
    && rm -rf /var/lib/apt/lists/*
COPY --from=uv /uv /usr/local/bin/uv

# They belong to the Python of the image. An environment of a repository does not see
# them. Nothing is built from source, and nothing comes in without the right hash.
COPY containers/images/sandbox/libraries.txt /tmp/libraries.txt
RUN uv pip install --system --no-cache --compile-bytecode --only-binary :all: \
        --require-hashes --requirement /tmp/libraries.txt \
    && rm /tmp/libraries.txt

# There is no screen for a chart.
ENV MPLBACKEND=Agg

# uv uses the Python of the image and fetches none.
ENV UV_PYTHON_DOWNLOADS=never

# A worker sets a user of its own. Without one the image does not run as root.
RUN useradd --uid 10001 --create-home agent
USER agent
