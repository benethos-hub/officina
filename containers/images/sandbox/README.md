# The image of the sandbox

An agent can run shell commands. Each of them runs in a container that is named the
sandbox, and this is the first image for it. It holds Git, Python and
[uv](https://docs.astral.sh/uv/), a tool that manages Python environments and
packages. It also holds libraries for documents, tables, charts and pictures, and a
program that opens the photos of many phones. A repository that needs other tools needs
an image of its own.

Docker is required. Build the image from the root of the repository:

```
sh containers/images/sandbox/build.sh
```

The build reaches the registries of the two base images, the package servers of Debian
and the package index of Python. Both base images are pinned by their digest. The
versions of Git and of the program for photos are those that Debian offers at the time of
the build.

The image does not run as root. It holds no credential.

A worker takes the image when the variable `OFFICINA_WORKER_SANDBOX_IMAGE` names
it. The [README of the repository](../../../README.md) says how to start such a
worker. An image of your own needs the commands `sh`, `cat`, `chmod`, `cut`, `dd`, `du`,
`find`, `grep`, `ls`, `rm`, `sleep`, `tail`, `tar`, `timeout`, `tr` and `wc`, and Git.
Its `sh` has to know the option `pipefail`.

The worker also has a program of its own that makes a picture or a document ready for a
model. The [README of the worker](../../../packages/worker/README.md#pictures-and-documents)
describes it. For that an image needs `python3` in version 3.11 or newer and the
libraries below apart from `matplotlib`. A photo in the format HEIC needs
`heif-thumbnailer` as well. Without a library or that program the kind of file that needs
it is not read.

A container of a worker carries the label `officina=sandbox`, and so does the network of
a sandbox. A sandbox goes with the workplace that it was started for. This lists what is
left when a worker was lost for good:

```
docker ps --all --filter label=officina=sandbox
docker network ls --filter label=officina=sandbox
```

A worker that starts removes the networks that nothing uses and that are older than an
hour.

Each sandbox with a network has one of its own with 16 addresses. The name of its bridge
on the machine begins with `offs-`. A Docker before 29.0 gives each network a large range
in place of that. It has about 31 of them for everything on the machine, and the setting
`default-address-pools` of its daemon makes room for more.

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
| pypdfium2 5.16.1 | draws the pages of a `.pdf` as pictures |

- These were the newest versions at the package index of Python, `pypi.org`, on
  2026-12-30. With what they need they are 21 packages. `libraries.txt` holds each in a
  fixed version with its hashes, and the build takes nothing else.
- `pypdf` comes with `cryptography`. A `.pdf` can be encrypted although it asks for no
  password, and the newer ones of that kind need it.
- `openpyxl` calculates no formula. An office program does so when it opens the file.
- They belong to the Python of the image. The environment of a repository does not see
  them, so they do not stand in the place of a package that is missing there.
- The image has 712 megabytes by the count of `docker image ls`, 318 of them for the
  libraries. The first chart in a container takes about 0.8 seconds.
- `libraries.txt` was made for Linux on an x86 processor. For newer versions run this in
  the folder and build the image again:

```
uv pip compile --upgrade --generate-hashes --only-binary :all: --python-version 3.15 --python-platform x86_64-manylinux_2_28 --custom-compile-command "see README.md" libraries.in -o libraries.txt
```

## The pages of a PDF

The library `pypdfium2` draws a page of a PDF. It holds PDFium, which the browser Chrome
uses for the same purpose, and what PDFium is made of. All of it comes in one package of
about 9 megabytes. No other program is needed.

| Part | Licence |
|---|---|
| pypdfium2 | Apache 2.0, or BSD with 3 clauses |
| PDFium | BSD with 3 clauses, and Apache 2.0 |
| the build of PDFium, simdutf, fast_float, FP16, LittleCMS, Brotli, HarfBuzz, musl | MIT, HarfBuzz in its older form |
| FreeType | FreeType Project License |
| V8 with the parts that it took over, Catapult, libyuv | BSD with 3 clauses |
| fdlibm | a licence of its own that asks for the notice alone |
| the C++ Big Integer Library | public domain |
| OpenJPEG | BSD with 2 clauses |
| Abseil, Highway, cpu_features | Apache 2.0, some files of the last one BSD with 2 clauses |
| LLVM libc, libunwind | Apache 2.0 with the exceptions of LLVM |
| Dragonbox | Apache 2.0 with the exceptions of LLVM, or Boost 1.0 |
| Anti-Grain Geometry 2.3 | a licence of its own that asks for the notice alone |
| libjpeg-turbo | IJG, and BSD with 3 clauses |
| libpng | libpng 2 |
| libtiff | libtiff |
| zlib | zlib |
| ICU | Unicode 3, with parts under BSD, MIT and similar ones |
| libgcc and libstdc++ | GPL 3 with the exception for the runtime of GCC |
| files of data beside the source | CC BY 4.0 |

- This is what the package says in its folder `licenses`, read on 2026-12-31. It lists the
  parts of every build, also of those for Android and for musl, which this image does not
  use. The package brings the texts along, and they stay in the image.
- The file for ICU also holds text of the GPL. It is there for scripts that configure the
  build of ICU, which have an exception for that use and are no part of the library.
- The file for libgcc and libstdc++ holds the GPL as a whole. It belongs to the builds for
  musl, and this image has the one for glibc, which holds neither of the two.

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

The variable `OFFICINA_SANDBOX_TESTS` holds the name of the image for pytest. In
a POSIX shell:

```
export OFFICINA_SANDBOX_TESTS=benethos-officina-sandbox
uv run pytest --cov
```

A test that needs the image is skipped when the variable is not set. The tests
call the command `docker`, so they run where that command is. That has to be
Linux, and not as root. They remove every container that they start.

Remove the image:

```
docker image rm benethos-officina-sandbox
```
