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

The first agent of a run has the type `dispatcher`, unless the request that
starts the run names another one.

Every agent can ask the level above a question. That is the agent that
spawned it, or a person for the first agent of a run.

An agent whose type names others in `spawns` can hand them parts of its task.
It waits until all of them have ended, and goes on with their results. The
settings of the server limit how many agents a run has, how deep its tree
becomes and how many requests to a model one turn makes. When an agent ends,
every agent below it that still works or waits is stopped.

### An adviser with a larger model

The type `adviser` answers a hard question with a larger model. It has no tools
and sees the question alone. When something is missing it asks back. No type of
the example may spawn it, since a larger model costs more. To give a type an
adviser:

1. Add `adviser` to the field `spawns` of the type that is to ask.
2. Say in its instructions when it is to ask.
3. Enter what stands behind the name `sonnet` in the settings of every worker,
   in the variable `AGENT_XT_WORKER_MODELS`, next to the name `default`. The file
   `.env.example` shows the form. Without the entry the adviser fails, and the
   agent that asked gets the reason.
4. Start the server and the workers again.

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
