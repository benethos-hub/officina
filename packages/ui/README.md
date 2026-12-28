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

The name of the folder is a placeholder. It is not a Python package and not
a member of the Python workspace.
