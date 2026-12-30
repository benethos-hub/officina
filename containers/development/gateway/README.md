# The model gateway for development

[LiteLLM](https://docs.litellm.ai) between a worker of Officina and the
Claude API. A worker is the process that runs an agent. The gateway listens
on the loopback address, port 44000, without TLS. It names each model
`<provider>/<model>` and offers four of Anthropic:

| Name | Model |
|---|---|
| `anthropic/haiku` | `claude-haiku-5-5`, the cheapest one, which most agents of the example use |
| `anthropic/sonnet` | `claude-sonnet-5-6`, which the adviser uses and the agent that leads the review of a repository |
| `anthropic/opus` | `claude-opus-5-6`, which the coordinator of a project uses. A request costs many times more than one to `anthropic/haiku`. |
| `anthropic/fable` | `claude-fable-5-2`, which no agent of the example uses. It costs twice as much as `anthropic/opus`, but for what it reads from the cache. |

These four names hold no version. Each leads to the newest one of its model, and
nothing follows by itself. When a newer one comes out, change the model with its
prices in `config.yaml` and the field `model` in the entries of the workers, also
in `setup.sh`. Then call that script again.

With a key of a second provider it offers five more. They run at the
inference service of Hetzner, which speaks the protocol of OpenAI. No type
of agent of the examples names one of them.

| Name | Model |
|---|---|
| `hetzner/glm-5.3` | `zai-org/GLM-5.3` |
| `hetzner/glm-5.3-flash` | `zai-org/GLM-5.3-Flash` |
| `hetzner/bienenelfe-1` | `Aleph-Alpha/Bienenelfe-1` |
| `hetzner/qwen4-35b` | `Qwen/Qwen4-35B-A3B` |
| `hetzner/bge-m3` | `BAAI/bge-m3`, an embedding model |

The key of that service is optional. Enter it in
`secrets/hetzner_api_key`, one line, the key alone, and call `setup.sh`
again. Without it `setup.sh` leaves the file empty, and these models refuse
a request. Starting the gateway without the key is not tested.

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
uv run --env-file containers/development/gateway/secrets/worker.env --env-file containers/development/server/secrets/worker.env benethos-officina-worker work --workdir docs
```

A run then starts in the web interface, with a small task such as "Name the
title of IDEAS.md." Each run costs money, and what the agent reads goes to the
Claude API.

`secrets/worker.env` sets the variable `OFFICINA_WORKER_MODELS`, which says
what stands behind the names `default`, `sonnet` and `opus`:

```
{"default": {"way": "gateway", "name": "anthropic/haiku", "protocol": "anthropic", "model": "claude-haiku-5-5"}, "sonnet": {"way": "gateway", "name": "anthropic/sonnet", "protocol": "anthropic", "model": "claude-sonnet-5-6"}, "opus": {"way": "gateway", "name": "anthropic/opus", "protocol": "anthropic", "model": "claude-opus-5-6"}}
```

All three are asked with the protocol of Anthropic, which LiteLLM speaks too. The
provider then keeps the prompts in a cache. The [README of the
worker](../../../packages/worker/README.md) describes the entries.

## The spending limit

The gateway refuses every request once 30 US dollars have been spent through
it. LiteLLM counts in dollars, not in euros. The limit stands in `config.yaml`
as `max_budget`. After a change of it, call `setup.sh` again.

- The limit is for the whole time, not for a month. LiteLLM demands a time
  after which the count starts again, and `budget_duration` sets ten years.
- LiteLLM computes what a request cost from its tokens. The count can differ
  from the bill of Anthropic. A limit in the account at Anthropic is the
  safer one.
- The image knows the prices of `anthropic/haiku`. A request with more than 100,000
  tokens in its prompt costs five times as much there, and LiteLLM counts that. What
  comes from the cache is a part of the prompt.
- The prices of the other three stand in `config.yaml`, taken from the [prices of
  Anthropic](https://platform.claude.com/docs/en/about-claude/pricing) on
  2026-12-30. A model without a price would not be counted.
- The prices of the models at Hetzner stand in `config.yaml` too. They are
  prices in euros, and LiteLLM adds them to the count as if they were US
  dollars. Compare them with the page of the provider before you rely on them.
- The check happens before a request, and the cost is known after it. The
  last request, and others that run at the same moment, can go past the limit.
- The count is kept in the database of the gateway and survives a restart.
  LiteLLM writes it about every 10 to 15 seconds. What was spent since the
  last time is lost when the container is killed.
- Without its database the gateway still answers for up to about a minute.
  Then it refuses every request.

To start the count at zero, remove the database and set the gateway up again.
The keys stay:

```
docker compose --project-directory containers/development/gateway down --volumes
sh containers/development/gateway/setup.sh
```

## What one run cost

A worker says with each request for which run, agent and project it is made.
It sends the three ids in the header `x-litellm-spend-logs-metadata`. LiteLLM
stores them with the tokens and the cost of the request. This shows what each
agent of a run cost. Put the id of the run in place of `ID`. It stands in the
address of the page of the run:

```
docker compose --project-directory containers/development/gateway exec -T database psql -U litellm <<'SQL'
select metadata->'spend_logs_metadata'->>'agent' as agent, count(*) as requests,
       sum(prompt_tokens) as tokens_in, sum(completion_tokens) as tokens_out,
       sum(spend) as dollars
from "LiteLLM_SpendLogs"
where metadata->'spend_logs_metadata'->>'run' = 'ID'
group by 1;
SQL
```

- With `project` in place of `run` it shows what the agents of a project
  cost. A run without a project has no such id.
- The requests of the judge that checks the commands of an agent, and its
  searches of the web, count for that agent.
- The newest requests are missing for some seconds.

A worker also names this system and its version in the header `User-Agent`.
LiteLLM counts requests, tokens and cost for each value of it, once with the
version and once without.

LiteLLM keeps the header with the ids to itself. That holds as long as the setting
`forward_client_headers_to_llm_api` stays off, as it is here. With it LiteLLM
hands every header that begins with `x-` on to the provider, the ids among
them. A test holds that the setting is missing. Version 1.108.35 behaves like
this, with the protocol of Anthropic too.

## The admin pages

LiteLLM has web pages of its own under <http://127.0.0.1:44000/ui/>. The user
is `admin`. `setup.sh` creates the password and writes it to
`secrets/admin_password`. To change it, remove that file and call the script
again. A login holds for 24 hours.

An admin sees what was spent, each request with its tokens and its cost, the
models and the keys. An admin can create, change and remove keys, and ask the
models from a page, which costs money. Whoever has this password can do nearly
all that the master key allows. No worker needs it.

The limit cannot be changed there. LiteLLM refuses another value for a setting
that stands in `config.yaml`.

The pages load their scripts, styles and fonts from the gateway. The source
of LiteLLM shows these contacts to other machines:

- The gateway asks GitHub for the newest release of LiteLLM once a page is
  open, at most once an hour. There is no switch for it. The request names no
  key.
- One page shows a picture that the browser loads from GitHub.
- Links lead to the documentation and to other pages of LiteLLM. The browser
  opens them only after a click.

The password does not leave the machine. LiteLLM compares it with the one that
`start.sh` hands over. The check against known leaks concerns the passwords of
further users, which this gateway does not have. `config.yaml` switches it
off.

## The version

The image follows the line of LiteLLM with long-term support, which is 1.108
now. As of 2026-12-28 the [page on supported versions](https://docs.litellm.ai/docs/enterprise/version_support)
names about 2027-02-10 as the end of its support. The next such line is 1.120,
planned for about 2027-01-26.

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

Reports about the use of LiteLLM are off until an admin switches them on.
`LITELLM_TELEMETRY_DISABLED` keeps them off. What the admin pages contact
stands in their section above.

The source of version 1.108.35 says so. What the container sends is not
tested.

## Notes

- A worker has a key that may ask the models above and nothing else.
  `add_client.py` names them and the ways to ask. A batch at the provider is
  refused, since LiteLLM does not compare the models in it with the list.
- The master key of LiteLLM may change the limit. It stays in
  `secrets/master_key`, and no worker needs it.
- The database holds the tokens and the cost of each request. The texts of
  the requests and the answers are not in it.
- LiteLLM reads the key of the Claude API from its environment.
  `start.sh` puts it there inside the container. The same holds for the key
  of the second provider.
- What an agent reads goes to the provider of its model. With a model at
  Hetzner that is Hetzner and not Anthropic.

Stop the gateway and keep the keys and the count:

```
sh containers/development/gateway/down.sh
```
