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

A worker can know several repositories below one folder. The option `--as` makes the
repository below the folder that is named, under a name of its own. Call the script
once for each:

```
python trial-repository/make.py ../repositories --as parking --name "Trial" --address trial@example.org
python trial-repository/make.py ../repositories --as garage --name "Trial" --address trial@example.org
```

The README of such a repository ends with its name. In everything else they are the
same, so this file tells them apart.

The folder `content` holds the files of this repository. One of its six tests
fails until the gap is closed:

```
cd ../parking
python -m unittest
```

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
