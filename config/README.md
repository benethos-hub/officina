# Agent types and workflows

The folder `agent-types` holds one Markdown file for each type of agent, and the
folder `workflows` one for each workflow. The server reads them at its start.
After a change it has to be started again. An agent that is under way keeps what
it began with.

A file begins with a head in YAML between two lines of three dashes. The text
after it holds up to 16,000 characters.

## Agent types

The text holds the instructions of the agent.

| Field | Meaning |
|---|---|
| `name` | the name of the type |
| `description` | one sentence for the agent that chooses a type |
| `model` | the logical name of its model. The settings of the worker say what stands behind it. |
| `tools` | the names of its tools: `read_file`, `list_folder`. May be left out. |
| `spawns` | the names of the types it may spawn. May be left out. |
| `adviser` | the logical name of a larger model that it may ask. May be left out. |

The larger model is being built. The field `adviser` has no effect yet.

The first agent of a run has the type `dispatcher`, unless the request that
starts the run names another one.

Every agent can ask the level above a question. That is the agent that
spawned it, or a person for the first agent of a run.

An agent whose type names others in `spawns` can hand them parts of its task.
It waits until all of them have ended, and goes on with their results. The
settings of the server limit how many agents a run has and how deep its tree
becomes.

## Workflows

A workflow says how to work on one kind of problem. The text is written for the
agent that leads the work. It names the stages, the types to spawn, what runs at
the same time, and when a review sends work back.

| Field | Meaning |
|---|---|
| `name` | the name of the workflow |
| `description` | one sentence on the kind of problem it is for |
| `lead` | the name of the type of the agent that leads it |

An agent that may spawn the lead of a workflow sees the workflow and can name it
when it spawns. The agent that leads gets the text. Nothing checks that it
follows it.

## The example

The files here are an example. The dispatcher picks the workflow
`question-about-files` and spawns a researcher. The researcher splits the
question, lets a reader work on each part and has a reviewer check the joined
answer.
