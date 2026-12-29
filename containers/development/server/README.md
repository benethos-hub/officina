# PostgreSQL and NATS for development

What the server of agent-xt needs when it runs from the repository.
PostgreSQL keeps the runs and their events. NATS is the messaging system
between the server and the workers. Both listen on the loopback address,
PostgreSQL on port 45433 and NATS on port 44223, without TLS.

Docker with Compose and `openssl` are required. Start both from the root of
the repository:

```
sh containers/development/server/setup.sh
```

The script creates the passwords in the folder `secrets`, which Git
ignores. It writes two files there:

| File | What it holds |
|---|---|
| `server.env` | the settings of the server |
| `worker.env` | how a worker reaches NATS |

It also creates `credentials_key` there. The server encrypts the credentials
for Git remotes with this key before it stores them. `server.env` names the
file with a path from the root of the repository, so start the server there.
When the key is lost, every credential has to be entered again.

A second call keeps the passwords, the key and the data. The README of the
repository says how to start the server, the web interface and a run.

Stop both and keep their data:

```
sh containers/development/server/down.sh
```

Remove the data as well:

```
docker compose --project-directory containers/development/server down --volumes
```

PostgreSQL takes its password only when it creates its data. When the
folder `secrets` is lost, remove the data and set both up again.
