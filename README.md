# agent-xt

agent-xt is planned as a system of AI agents that work together on IT
projects. The agents can write code. A server collects what they report
and shows it.

The project is in its planning stage. The repository holds its rough
structure and no working code. [docs/IDEAS.md](docs/IDEAS.md) collects
the ideas so far and says which of them are decided.
[docs/FIRST_SLICE.md](docs/FIRST_SLICE.md) describes the first version
that is to work from start to end.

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
