# The model gateway for development

[LiteLLM](https://docs.litellm.ai) between a worker of agent-xt and the
Claude API. A worker is the process that runs an agent. The gateway listens
on the loopback address, port 44000, without TLS. It offers two models:

| Name | Model |
|---|---|
| `haiku` | `claude-haiku-5-5`, the cheaper one, which the examples use |
| `sonnet` | `claude-sonnet-5-6` |

Docker with Compose, `openssl` and a key of the Claude API are required.
Enter the key in `containers/development/gateway/secrets/anthropic_api_key`,
one line, the key alone. Git ignores the folder `secrets`. Then start the
gateway from the root of the repository:

```
sh containers/development/gateway/setup.sh
```

The script starts LiteLLM and a PostgreSQL of its own. It creates their keys
and passwords and writes `secrets/worker.env`, which holds what a worker needs
to reach the gateway.
After a change of the key of the Claude API, call the script again.

## A run

PostgreSQL, NATS and the server must run, as the
[README of the repository](../../../README.md) says. This starts a worker that
asks the gateway:

```
uv run --env-file containers/development/gateway/secrets/worker.env --env-file containers/development/server/secrets/worker.env agent-xt-agents work --workdir docs
```

A run then starts in the web interface, with a small task such as "Name the
title of IDEAS.md." Each run costs money, and what the agent reads goes to the
Claude API.

`secrets/worker.env` sets the variable `AGENT_XT_WORKER_MODELS`, which says
what stands behind the name `default`:

```
{"default": {"way": "gateway", "name": "haiku"}}
```

## The spending limit

The gateway refuses every request once 30 US dollars have been spent through
it. LiteLLM counts in dollars, not in euros. The limit stands in `config.yaml`
as `max_budget`. After a change of it, call `setup.sh` again.

- The limit is for the whole time, not for a month. LiteLLM demands a time
  after which the count starts again, and `budget_duration` sets ten years.
- LiteLLM computes what a request cost from its tokens. The count can differ
  from the bill of Anthropic. A limit in the account at Anthropic is the
  safer one.
- The image knows the price of `haiku`. The price of `sonnet` stands in
  `config.yaml`, taken from the [prices of
  Anthropic](https://platform.claude.com/docs/en/about-claude/pricing) on
  2026-12-29. A model without a price would not be counted.
- The check happens before a request, and the cost is known after it. The
  last request, and others that run at the same moment, can go past the limit.
- The count is kept in the database of the gateway and survives a restart.
  LiteLLM writes it about every 10 to 15 seconds. What was spent since the
  last time is lost when the container is killed.
- Without its database the gateway still answers for up to about a minute.
  Then it refuses every request.

This was tried with a stand-in for the Claude API. To start the count at zero,
remove the database and set the gateway up again. The keys stay:

```
docker compose --project-directory containers/development/gateway down --volumes
sh containers/development/gateway/setup.sh
```

## The version

The image follows the line of LiteLLM with long-term support, which is 1.108
now. The [page on supported versions](https://docs.litellm.ai/docs/enterprise/version_support)
names about 2027-02-10 as the end of its support. The next such line is 1.120,
planned for about 2027-01-26. This was read on 2026-12-28.

`compose.yaml` pins the image by its tag and its digest. A patch of the line
changes these two and no more.

## What LiteLLM fetches by itself

LiteLLM fetches newer lists from the network unless it is told not to. This
version has no single switch for that. `compose.yaml` sets five variables,
and LiteLLM then uses the lists inside the image:

| Variable | List |
|---|---|
| `LITELLM_LOCAL_MODEL_COST_MAP` | models and their prices |
| `LITELLM_LOCAL_ANTHROPIC_BETA_HEADERS` | headers for the Claude API |
| `LITELLM_LOCAL_BLOG_POSTS` | posts of the LiteLLM blog |
| `LITELLM_LOCAL_AUTOROUTER_PRESETS` | presets for choosing a model |
| `LITELLM_LOCAL_POLICY_TEMPLATES` | templates for policies |

Two contacts have no switch among these:

- The check for a newer release. It happens only when a client with the key
  asks the gateway for it, not at the start.
- The check of passwords against known leaks. It concerns users with
  passwords, which this gateway does not have. When it happens was not
  traced further.

This was read in the source of version 1.108.35. The traffic of the container
was not measured.

## Notes

- A worker has a key that may ask the models and nothing else. The master
  key of LiteLLM may change the limit. It stays in `secrets/master_key`, and
  no worker needs it.
- The database holds the tokens and the cost of each request. The texts of
  the requests and the answers are not in it.
- LiteLLM reads the key of the Claude API from its environment.
  `start.sh` puts it there inside the container.

Stop the gateway and keep the keys and the count:

```
sh containers/development/gateway/down.sh
```
