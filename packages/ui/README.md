# agent-xt-ui

The web interface of the agent-xt server, in TypeScript with React. It
shows results, messages and the history of the agents in real time.

agent-xt is a system of AI agents that work together on IT projects. The
[README of the repository](../../README.md) describes it.

The interface is built with Vite, a build tool for web pages. Node 26 is
required, or at least 24.15 or 22.22.2 of the older lines.

```
npm ci
npm run dev
```

The second command serves the interface for development. It passes requests
under `/api` on to the server, which it expects on port 8400 of the same
machine.

`src/api/schema.ts` holds the types of the API. It is generated from the
description of the API in `packages/server/openapi.json`. After a change of
that file `npm run types` writes it anew.

| Folder in `src` | What it holds |
|---|---|
| `api` | the types of the API, and the requests that change something |
| `live` | what the pages show, kept up to date over WebSockets |
| `views` | the pages and their parts |

`views` uses `live` and `api`, and `live` uses `api`. `main.tsx` starts the
interface, and `App.tsx` picks the page.

| Page | Address | What it is for |
|---|---|---|
| waiting for you | `#/waiting` | decide on commands and answer questions of all runs |
| projects | `#/projects` | list the projects and enter one. The first page. |
| a project | `#/projects/<id>` | its threads, its instructions, its settings and its repository |
| the console of a project | `#/consoles/<id of the project>` | talk to the coordinator, see what it did, decide on what waits in the project, its threads and the notes of the coordinator |
| a thread | `#/threads/<id>` | its runs in their order, the next task, a message to the agent at work |
| runs without a project | `#/runs` | list them and start one |
| a run | `#/runs/<id>` | its agents, its events and the agent that is picked |

The card of the repository takes the credential for the remote of a project. A person
can set it, replace it and remove it. No request returns it, so the page only says
whether there is one.

Each page has an address behind the `#`. The module `views/address.ts` holds
them all. A reload and a link lead to the same page, and
the server knows none of these addresses.

One connection tells the open page what changed in the lists. `live/loaded.ts`
then loads what the change concerns. The page of a run has a connection of its own
for its events. So have the page of a thread and the console while a run of them
works.

The same connection says how far the answer of a model is. The page of a run shows it
at the request that waits, and a thread and a console at the run that works. There the
page also says how full the context of each agent at work is. The page of a run says it
for every agent. `live/signs.ts` counts the seconds on between two signs and drops one
that is older than 30 seconds.

The console shows the newest 20 runs until a person asks for older ones. It loads the
events of each run that it shows, to say what the coordinator did there. The page
stays at its end while it grows, until a person scrolls up.

The answers on the pages of a console and of a thread are shown as Markdown, with the
library `react-markdown` and its extension `remark-gfm` for tables. HTML in an answer
is shown as text. A picture is not loaded, since the browser would then ask an address
that a model chose. Its address is shown in its place. Only an address that begins with
`http` or `https` becomes a link. It opens in a new tab. All other texts of agents are
shown as they are.

The colours follow the system until a person picks light or dark. The browser keeps
that choice.

The name of the folder is a placeholder. It is not a Python package and not
a member of the Python workspace.
