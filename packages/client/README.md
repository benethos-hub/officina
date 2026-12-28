# agent-xt-client

What a worker needs to reach the server of agent-xt over NATS, a messaging
system. A worker is the process that runs an agent.

agent-xt is a system of AI agents that work together on IT projects. The
[README of the repository](../../README.md) describes it.

The module `connection` opens the connection. Through it a worker opens a
run and reports the events of an agent.

Decided 2026-12-29: this content moves into the agents package. The
package then holds the Python client of the HTTP API of the server and
nothing else. Until the move, nothing new that speaks NATS is added
here.

The name of the package is a placeholder.
