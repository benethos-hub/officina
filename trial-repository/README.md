# The trial repository

A small repository for agents that change files and run commands. The tests of
agent-xt use it, and a person can use it to try a run. An agent works on a copy
of it, so nothing else is at stake.

It holds a module in plain Python with its tests and a README. It needs no
package and no network. One gap is there on purpose: the README describes the
function `receipt`, a test expects it, and the module lacks it. The task of a run
is to close this gap.

Python and Git are required. Make the repository at a path that is new or empty:

```
python trial-repository/make.py ../parking --name "Trial" --address trial@example.org
```

The script reads no configuration of Git on the machine. The author goes into the
one commit that it makes. Take an address on a domain reserved for examples.

The folder `content` holds the files of the repository. One of its six tests
fails until the gap is closed:

```
cd ../parking
python -m unittest
```
