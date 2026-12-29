# Agent types

The folder `agent-types` holds one Markdown file for each type of agent. The
server reads them at its start. After a change it has to be started again. An
agent that is under way keeps the type it began with.

A file begins with a head in YAML between two lines of three dashes. The text
after it holds the instructions of the agent, up to 16,000 characters.

| Field | Meaning |
|---|---|
| `name` | the name of the type |
| `description` | one sentence for the agent that chooses a type |
| `model` | the logical name of its model. The settings of the worker say what stands behind it. |
| `tools` | the names of its tools: `read_file`, `list_folder`. May be left out. |
| `spawns` | the names of the types it may spawn. May be left out. |
| `adviser` | the logical name of a larger model that it may ask. May be left out. |

The larger model is being built. The field `adviser` has no effect yet. The
first agent of a run has the type `reader`.

Every agent can ask the level above a question. That is the agent that
spawned it, or a person for the first agent of a run.

An agent whose type names others in `spawns` can hand them parts of its task.
It waits until all of them have ended, and goes on with their results. The
settings of the server limit how many agents a run has and how deep its tree
becomes.
