# The trial repositories

Two small repositories for agents that change files and run commands. The tests of
Officina use them, and a person can use them to try a run. An agent works on a copy
of one, so nothing else is at stake.

## Parking fees

The first one holds a module in plain Python with its tests and a README. It needs no
package and no network. One gap is there on purpose: the README describes the
function `receipt`, a test expects it, and the module lacks it. The task of a run
is to close this gap.

Python and Git are required. Make the repository at a path that is new or empty:

```
python trial-repository/make.py ../parking --name "Trial" --address trial@example.org
```

The script reads no configuration of Git on the machine. The author goes into the
one commit that it makes. Take an address on a domain reserved for examples.

The folder `content` holds the files of this repository. One of its six tests
fails until the gap is closed:

```
cd ../parking
python -m unittest
```

## In a run

The quickest trial needs neither of these. A new project can ask for an empty
repository, and a first task can ask for a small module with its test.

A project gets one of these through a Git server. It then names the address of the
repository there. There are two ways to such an address.

A plain web server is enough to fetch from it. Nothing can be pushed there:

```
cd ../parking
git update-server-info
python -m http.server --bind 127.0.0.1 8000
```

The address is `http://127.0.0.1:8000/.git`. It has no TLS, so the server of Officina
needs `OFFICINA_SERVER_REMOTES_WITHOUT_TLS=127.0.0.1:8000`. A later commit is served
after `git update-server-info` ran again. The worker has to run on the same machine.

The [Git server for trials and tests](../containers/test-git-server/README.md) holds
the parking repository from its set-up on, and it takes a push.

## Old packages

The second one is for the skill `refresh-dependencies`. The option `--content` names it:

```
python trial-repository/make.py ../mirrors --content old-packages --name "Trial" --address trial@example.org
```

It holds a module with its tests, a lock file of uv, an image and two actions. All
versions are old, and that is on purpose. Leave them alone when the packages of Officina
itself are brought up to date. The task of a run is to bring them up to date:

| What | What should become of it |
|---|---|
| idna 3.4 | moves to the newest version, which mends known vulnerabilities |
| attrs 22.1.0 | moves to 22.2.0. What is newer lies past the limit `<23` and needs a decision. |
| packaging 23.0 | stays. A comment in `pyproject.toml` holds it back. The limit allows a newer one, and the tests pass with it. |
| the image and the actions | are listed and stay |

The tests need uv and a network for the packages:

```
cd ../mirrors
uv run python -m unittest
```

The files that pin a version end with `.trial` in the folder `old-packages`, so that no
tool takes them for files of Officina. The script takes that ending off.
