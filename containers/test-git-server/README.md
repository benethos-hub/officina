# A Git server for trials and tests

Forgejo is a Git server with a web interface and an API. Here it is the remote for
trials and tests. It holds nothing that is worth keeping. It listens on port 44300
of the loopback address, without TLS and without SSH. Nobody can register.

It does not settle which Git server stands beside agent-xt later. No agent uses it
yet.

Docker with Compose, `openssl`, Git and `python3` are required. Set it up from the
root of the repository:

```
sh containers/test-git-server/setup.sh
```

The script removes an earlier server with its data and starts a new one. It makes

- the user `trial` with a password,
- the private repository `parking` from the folder
  [trial-repository](../../trial-repository/README.md),
- a token that is limited to this repository.

Password and token lie in the folder `secrets`, which Git ignores. The file
`secrets/tests.env` says how to connect. The script prints neither of them.

The variable `AGENT_XT_GIT_SERVER_TESTS` names the file for pytest. A path that is
not absolute counts from the root of the repository. In a POSIX shell:

```
export AGENT_XT_GIT_SERVER_TESTS=containers/test-git-server/secrets/tests.env
uv run pytest --cov
```

A test that needs the server is skipped when the variable is not set. Each test makes
private repositories with random names and removes them at its end. The tokens that it
makes stay until the set-up runs again. Each of them is limited to one repository.

## What a token can do

Measured on 2026-12-29 with Forgejo 15.0.15. The token has the scope
`write:repository` and is limited to one repository.

| Where | Fetch | Push | API |
|---|---|---|---|
| its own repository | yes | yes | read the repository, open and read a request to merge |
| another private repository | refused with 403 | refused with 403 | not found |
| another public repository | yes | refused with 403 | not tried |

- Git takes the token over HTTP as the password, with any name of a user, or in a
  header.
- The token does not stop a forced push, nor the removal of a branch.
- A comment on a request to merge needs the scope `write:issue` too. New repositories,
  the data of the user and the list of tokens are refused.
- A token with the scope `read:repository` fetches and does not push.
- Only the API can limit a token to a repository. The command `forgejo admin` cannot.
- The API knows a pushed branch a moment after Git is done, about half a second in the
  trials. Until then a request to merge it gives 404. The fixture `git_server` of the
  tests has one function that waits for it.
- A push to a repository that does not exist gives 500.

Remove the server and its data:

```
sh containers/test-git-server/down.sh
```
