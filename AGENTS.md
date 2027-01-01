# Working guidelines

How to work in this repository. Read this before making changes.

Officina is a system of AI agents that work together on projects. A
server collects what they report and shows it. Where to read more:

- [README.md](README.md): what the system does, how to set it up and
  run it.
- [docs/DECISIONS.md](docs/DECISIONS.md): what is decided today, and
  what is open. Read its part on a subject before you change something
  there. What it does not list is open too. Ask before you build on it.
- [docs/README.md](docs/README.md): the list of the designs with the
  state of each. A section of a design beyond its first is no decision.
- [docs/IDEAS.md](docs/IDEAS.md): the ideas, with the state of each.
- The README of each package: its folders and modules.

## Golden rules

1. **English in the repo.** Code, comments, docstrings, documentation
   and commit messages are English. Conversation with the user may be
   German.
2. **A proposal is not a decision.** Only what the user confirmed is
   settled. Do not build on a proposal as if it were decided. Do not
   word a proposal as a fixed rule, with "always" or "never", before the
   user decided it. Do not read a priority or a decision into an
   ambiguous remark. Ask when it is unclear whether something is
   settled.
3. **Secrets never travel.** No password, token or key in a versioned
   file, a log line or a response. The one exception stands in
   docs/DECISIONS.md: the response that makes a secret for a person
   shows it once.
4. **The repo stands on its own.** No references to the author's other
   repositories, local filesystem paths or email addresses in versioned
   files.
5. **A push happens on the word of the user alone.**

## Hard points of the system

- A worker reaches the system through NATS alone. It gets no direct
  access to the database.
- The server alone writes to PostgreSQL. The browser talks to the
  server alone.
- The server has three layers: `web` and `intake` at the top, `domain`
  in the middle, `data` at the bottom. Imports point down only.
- A shell command of an agent runs in a container. It has no access to
  the network, unless the type of its agent allows it.
- Runs against a real provider use the cheapest Claude model.
  docs/DECISIONS.md names the agents that use another one.

## Writing

These rules hold for every text someone reads in the repository:
documentation, code comments, docstrings, commit messages, and the texts
of the user interface and the command line.

- Short, simple sentences. One statement each, few nested clauses.
- No semicolons in running text. Write two sentences instead.
- Few dashes as sentence breaks. Use a full stop or a plain clause.
- Professional tone. No filler and no stock phrases.
- Factually correct. State only what the code or a checked source says.
  Mark anything unverified as such.
- Names are plain English words that say what a thing is. No `Manager`,
  `Helper`, `Utils` or `Base` unless it is one. A module is named for
  its subject, not for a pattern it uses.
- A text for someone outside the project explains every name of this
  project it uses, or leaves the name out.

## Recording decisions

- A decision from a conversation goes into docs/DECISIONS.md, in words
  of its own, in English, with its date. It replaces the entry that it
  changes. Git keeps the old one.
- Never the user's wording, in no language, and never who proposed what.
- Record as decided only what the user decided. Give no reason the user
  did not give.

## Git

- Enable the hooks once per clone with
  `git config core.hooksPath .githooks`. There are four: `pre-commit`,
  `pre-merge-commit`, `commit-msg` and `pre-push`. They share the checks
  in `.githooks/checks.sh`.
- The hooks refuse settings, keys and state files, and lines with a
  credential, an address on a domain not reserved for examples, a path
  of a machine or a character nobody sees. They read what is staged,
  what a merge brings in, the message, and before a push each commit
  that the remote lacks.
- Examples use `example.org` and `.example`. A line that must show a
  refused form ends with `pragma: allowlist secret`, one with an unseen
  character with `pragma: allowlist unseen`.
- A new hook is added with `git add --chmod=+x`. Windows does not keep
  that bit by itself.
- `.gitattributes` stores every text file with LF line endings.
- A commit that a Claude model worked on ends with the line
  `Co-Authored-By: Claude`, followed by the address of Anthropic that
  takes no reply. The line names no model.

## Layout

- The Python packages are under `packages/` and form one uv workspace.
  `packages/frontend` is the web interface and no member of it.
- The modules of a package are grouped into folders by subject. A folder
  `shared` holds what at least two folders of its package use. What one
  folder uses stays there. A package of one module stays as it is, and
  `packages/common` gets no folder `shared`.
- Tests hold the layout and which part may import which. The README of
  a package names its test.
- A new package is entered in `tests/test_layout.py`, in
  `PYTHON_PACKAGES` and `MAY_IMPORT`, and in the lists of the root
  `pyproject.toml`. `TYPED_TESTS` there names the packages whose tests
  mypy reads.

## Checks

Run them before a commit. `uv sync` creates the environment.

```
uv run ruff format --check
uv run ruff check
uv run mypy
uv run pytest --cov
```

- Set `OFFICINA_POSTGRES_TESTS` and `OFFICINA_NATS_TESTS` for the checks
  before a commit. Without them those tests are skipped. The README says
  how, and which other groups of tests there are. With
  `OFFICINA_NO_SKIPS` a skipped test fails.
- The run on GitHub does not replace these checks. It leaves out the
  tests that need the sandbox or the Git server, and those that start
  a server and a worker together.
- For the web interface, in `packages/frontend`: `npm run lint`,
  `npm run typecheck`, `npm run test`, `npm run build` and
  `npm run types:check`.
- After a change to the API, run
  `uv run python packages/server/scripts/write_openapi.py`, then
  `npm run types` in `packages/frontend`.
- A line has at most 88 characters, a function at most 50 statements,
  12 branches and a complexity of 10, a module at most 500 lines. The
  tests cover at least 60 % of the code.
