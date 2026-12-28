# Containers

What the containers of agent-xt need: the files for Docker Compose, in
folders laid out by purpose.

| Folder | What it holds |
|---|---|
| `development/server` | PostgreSQL and NATS for a server that runs from the repository |
| `test-database` | PostgreSQL for the tests |
| `test-nats-server` | NATS with JetStream for the tests |

- Every port is published on the loopback address only.
- No password stands in a versioned file. A script named `setup.sh`
  creates the passwords in a folder named `secrets` beside it. Git ignores
  that folder.

Containers run with Docker Compose first. Kubernetes comes later.
