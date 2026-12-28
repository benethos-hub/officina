# agent-xt

agent-xt is planned as a system of AI agents that work together on IT
projects. The agents can write code. A server collects what they report
and shows it.

A first version works from start to end. One agent reads files to work on
a small task and reports its steps. The server stores them in PostgreSQL,
and the web interface shows them as they arrive.
[docs/FIRST_SLICE.md](docs/FIRST_SLICE.md) describes this version.
[docs/IDEAS.md](docs/IDEAS.md) collects the ideas for the rest and says
which of them are decided.

## Layout

| Folder | What it holds |
|---|---|
| `packages/common` | what the other packages share |
| `packages/server` | the command and control server, which receives what the agents report |
| `packages/client` | a Python client of the API of the server |
| `packages/agents` | the agents, built on Pydantic AI, a Python framework for agents on language models |
| `packages/ui` | the web interface of the server, in TypeScript with React |
| `containers` | the definitions of the images and the files for Docker Compose |
| `docs` | the documentation |
| `tests` | the tests that hold the layout of the repository |

The cut of the packages is provisional and their names are placeholders.

The four Python packages form one workspace of
[uv](https://docs.astral.sh/uv/), a tool that manages Python
environments and packages. The root `pyproject.toml` holds the
development tools and their configuration for all of them.

## Set-up

uv is required. It installs Python 3.13 or newer by itself. The web
interface needs Node 26, or at least 24.15 or 22.22.2 of the older lines.

```
git config core.hooksPath .githooks
uv sync
npm ci --prefix packages/ui
```

The first line enables the pre-commit hook of the repository. It refuses
a commit that carries a secret, a private address or a path of a
machine. The second line creates the environment with the packages and
the development tools. The third line installs the packages of the web
interface.

## Running it

PostgreSQL and NATS, the messaging system between the server and the
agents, run in containers. Docker with Compose and `openssl` are required.
The first line starts both and creates their passwords. The second line
creates the tables of the database, and the third starts the server.

```
sh containers/development/server/setup.sh
uv run --env-file containers/development/server/secrets/server.env agent-xt-server migrate
uv run --env-file containers/development/server/secrets/server.env agent-xt-server serve
```

The web interface runs in a second terminal. It is then at
<http://127.0.0.1:5173>.

```
npm run dev --prefix packages/ui
```

An agent needs a language model. Copy `.env.example` to `.env`, which Git
ignores, and enter in the part of the worker what stands behind the name
`default`. The file explains the two ways to reach a model. The folder
[containers/development/gateway](containers/development/gateway/README.md)
holds a gateway to the Claude API. Then start a run in a third terminal:

```
uv run --env-file .env --env-file containers/development/server/secrets/worker.env agent-xt-agents run --task "Read IDEAS.md and say what this project is about." --workdir docs --model default
```

The second file holds the way to NATS and its password. It comes last, so
its values replace the examples in `.env`. The command prints the id of
the run, which then appears in the web interface.

The agent can read every file below the folder after `--workdir`. What it
reads goes to the model and to the server. Do not name a folder that holds
passwords or keys. The root of this repository is one, once `.env` and the
folders named `secrets` are there.

The server has no login. It listens on the loopback address only.

## Checks

```
uv run ruff format --check
uv run ruff check
uv run mypy
uv run pytest --cov
```

The web interface has checks of its own. They run in `packages/ui`:

```
npm run lint
npm run typecheck
npm run test
npm run build
npm run types:check
```

The last one fails when the generated types differ from the description of
the API in `packages/server/openapi.json`.

The checks of the Python packages hold these limits:

- A line has at most 88 characters.
- A function has a complexity of at most 10, at most 12 branches and at
  most 50 statements.
- The tests cover at least 80 % of the code.
- A module has at most 500 lines.
