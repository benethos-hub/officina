# The image for commands

An agent can run shell commands. Each of them runs in a container, and this is the
first image for it. It holds Git, Python and
[uv](https://docs.astral.sh/uv/), a tool that manages Python environments and
packages. It also holds libraries for documents, tables, charts and pictures, and a
program that opens the photos of many phones. A repository that needs other tools needs
an image of its own.

Docker is required. Build the image from the root of the repository:

```
sh containers/commands/build.sh
```

The build reaches the registries of the two base images, the package servers of Debian
and the package index of Python. Both base images are pinned by their digest. The
versions of Git and of the program for photos are those that Debian offers at the time of
the build.

The image does not run as root. It holds no credential.

A worker takes the image when the variable `OFFICINA_WORKER_COMMAND_IMAGE` names
it. The [README of the repository](../../README.md) says how to start such a
worker. An image of your own needs the commands `sh`, `sleep`, `timeout`, `chmod`,
`dd` and `rm`, and Git. Its `sh` has to know the option `pipefail`.

The worker also has a program of its own that makes a picture or a document ready for a
model. The [README of the worker](../../packages/worker/README.md#pictures-and-documents)
describes it. For that an image needs `python3` in version 3.13 or newer and the
libraries below apart from `matplotlib`. A photo in the format HEIC needs
`heif-thumbnailer` as well. Without a library or that program the kind of file that needs
it is not read.

A container of a worker carries the label `officina=commands`. It goes with the
working copy that it was started for. This lists what is left when a worker was
lost for good:

```
docker ps --all --filter label=officina=commands
```

A new build takes the place of the image with that name. A worker that runs takes it for
its next container, without a restart.

## The libraries

| Library | What for |
|---|---|
| python-docx 1.2.0 | writes and reads documents in the form `.docx` |
| openpyxl 3.1.5 | writes and reads tables in the form `.xlsx` |
| matplotlib 3.11.2 | draws charts as `.png`, `.svg` or `.pdf` |
| pillow 13.0.0 | reads and writes pictures |
| pypdf 7.4.2 | reads the text of a `.pdf` |

- These were the newest versions at the package index of Python, `pypi.org`, on
  2026-12-30. With what they need they are 20 packages. `libraries.txt` holds each in a
  fixed version with its hashes, and the build takes nothing else.
- `pypdf` comes with `cryptography`. A `.pdf` can be encrypted although it asks for no
  password, and the newer ones of that kind need it.
- `openpyxl` calculates no formula. An office program does so when it opens the file.
- They belong to the Python of the image. The environment of a repository does not see
  them, so they do not stand in the place of a package that is missing there.
- The image has 697 megabytes by the count of `docker image ls`, 303 of them for the
  libraries. The first chart in a container takes about 0.8 seconds.
- `libraries.txt` was made for Linux on an x86 processor. For newer versions run this in
  the folder and build the image again:

```
uv pip compile --upgrade --generate-hashes --only-binary :all: --python-version 3.15 --python-platform x86_64-manylinux_2_28 --custom-compile-command "see README.md" libraries.in -o libraries.txt
```

## The photos of a phone

Many phones store a photo in the format HEIC, and the library `pillow` does not read it.
The program `heif-thumbnailer` turns such a photo into a PNG. It is a package of Debian,
and these packages come with it. They need about 6 megabytes.

| Package | What for | Licence |
|---|---|---|
| heif-thumbnailer | the program | MIT, and LGPL 3 or later |
| libheif1, libheif-plugin-libde265, libheif-plugin-dav1d | read the file | LGPL 3 or later |
| libde265-0 | unpacks the photo | LGPL 3 or later |
| libdav1d7 | unpacks pictures of another format, and libheif asks for it | BSD, 2 clauses |
| libpng16-16t64 | writes the PNG | libpng |
| libsharpyuv0 | converts colours | BSD, 3 clauses |

- The licences are those that Debian names for the files in these packages, read on
  2026-12-30.
- The image can read such a photo and write none. Debian recommends an encoder with
  libheif that is under the GPL, and the build leaves out what is only recommended.
- `heif-dec` of the package `libheif-examples` can do more. It brings the library
  `libjbig0`, which is under the GPL, so it is not in the image.
- An agent can call the program in a command as well. This gives a photo in its whole size,
  upright: `heif-thumbnailer -p -s 100000 photo.heic photo.png`.

## Tests

The variable `OFFICINA_CONTAINER_TESTS` holds the name of the image for pytest. In
a POSIX shell:

```
export OFFICINA_CONTAINER_TESTS=benethos-officina-commands
uv run pytest --cov
```

A test that needs the image is skipped when the variable is not set. The tests
call the command `docker`, so they run where that command is. That has to be
Linux, and not as root. They remove every container that they start.

Remove the image:

```
docker image rm benethos-officina-commands
```
