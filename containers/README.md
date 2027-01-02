# Containers

What the containers of Officina need: the files for Docker Compose and the
definition of an image, in folders laid out by purpose.

| Folder | What it holds |
|---|---|
| `development/gateway` | LiteLLM, the gateway to the language models, for a worker that runs from the repository |
| `development/server` | PostgreSQL and NATS for a server that runs from the repository |
| `images/sandbox` | the image of the sandbox, in which the shell commands of an agent run |
| `test-database` | PostgreSQL for the tests |
| `test-nats-server` | NATS with JetStream for the tests |
| `test-git-server` | Forgejo, a Git server, as the remote for trials and tests |

- Every port is published on the loopback address only.
- No password and no key stands in a versioned file. A script named
  `setup.sh` creates the passwords and tokens in a folder named `secrets` beside it.
  Git ignores that folder. A key of a provider is entered there by hand.

The servers run with Docker Compose. A worker starts the sandboxes itself.

## Images

The definition of an image lies in `images/<name>`, so far that of the sandbox. An image
is built with the root of the repository as the context.
