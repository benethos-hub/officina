# The model gateway for development

[LiteLLM](https://docs.litellm.ai) between a worker of agent-xt and the
Claude API. A worker is the process that runs an agent. The gateway offers
one model under the name `sonnet`, which stands for `claude-sonnet-5-6`. It
listens on the loopback address, port 44000, without TLS.

Docker with Compose, `openssl` and a key of the Claude API are required.
Enter the key in `containers/development/gateway/secrets/anthropic_api_key`,
one line, the key alone. Git ignores the folder `secrets`. Then start the
gateway from the root of the repository:

```
sh containers/development/gateway/setup.sh
```

The script creates the key that clients of the gateway use and writes
`secrets/worker.env`, which holds what a worker needs to reach the gateway.
After a change of the key of the Claude API, call the script again.

## A run

PostgreSQL, NATS and the server must run, as the
[README of the repository](../../../README.md) says. Each run costs money,
and what the agent reads goes to the Claude API. This starts one with a
small task:

```
uv run --env-file containers/development/gateway/secrets/worker.env --env-file containers/development/server/secrets/worker.env agent-xt-agents run --task "Name the title of IDEAS.md." --workdir docs --model default
```

`secrets/worker.env` sets the variable `AGENT_XT_WORKER_MODELS`, which says
what stands behind the name `default`:

```
{"default": {"way": "gateway", "name": "sonnet"}}
```

## Notes

- The key of the clients is the master key of LiteLLM. It may also change
  the settings of the gateway. Keys with fewer rights need a database,
  which this set-up does not have.
- LiteLLM reads the key of the Claude API from its environment.
  `start.sh` puts it there inside the container.

Stop the gateway and keep the keys:

```
sh containers/development/gateway/down.sh
```
