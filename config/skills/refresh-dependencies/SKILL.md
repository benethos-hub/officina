---
name: refresh-dependencies
description: Brings what a project depends on up to date. It covers packages, images of containers, the actions of a pipeline and the version of Python. It measures the newest versions and known vulnerabilities, takes over what can be tested here and lists what needs a decision. Use it when a task asks to update dependencies, or asks what is outdated.
license: MIT
compatibility: Its program needs a network for commands, to ask the public sources.
metadata:
  officina-programs: git uv
  officina-network: true
---

# Bring the dependencies of a project up to date

The skill has one program, `versions.py`. It finds every version that a repository pins, asks the public sources for newer ones and for known vulnerabilities, and prints afterwards what moved. The folder `scripts/pinned` holds its parts, and you need not read them.

Work with this program, also when your task describes another way. Do not ask a source yourself, and take no version from memory. The sandbox has no `npm`, `docker`, `gh` or `pip-audit`, and the checks refuse `curl` and `wget`. So do not look for them.

A project depends on more than its lock file. Images, the actions of a pipeline and the version of the language grow old too. Change what you can test here. List the rest.

- **The task asks for a refresh:** go the whole way below.
- **It only asks what is outdated:** go the steps 1 and 3, change nothing and answer.
- **It names certain packages:** go the whole way, and take over these alone, as with `uv lock --upgrade-package idna`.

## Four rules

- **Measure.** The newest version comes from its source, through the program of this skill. What you remember is old.
- **Leave alone what the project holds back.** Its files, its instructions and its memory say what that is. Name it in your answer with the place that says so. This holds for a version with a known vulnerability too. Name the vulnerability, and leave the decision to a person.
- **Only what was tested counts as taken over.** What you cannot test here is listed and not changed. When your task asks for such a change all the same, make it and say that nobody tried it.
- **A limit belongs to the project.** Do not raise or remove one, such as `<2`, unless your task says so.

## What can be done here

| What | Here |
|---|---|
| Python packages in a `uv.lock` | take over, test, commit |
| Python packages in a list with exact versions, such as `requirements.txt` | take over, test, commit |
| Python packages with another tool | take over when the environment of the project has that tool, otherwise list |
| packages of another language | list. The sandbox has no program for them. |
| images of containers | list. Nothing here builds or starts one. |
| actions of a pipeline, hooks for commits | list. No pipeline runs here. |
| the version of Python or of another language | list. It is a decision. |

## The way

### 1. Read what holds

Read the README, files such as `AGENTS.md` and `CLAUDE.md`, the settings of a bot such as `renovate.json` or `.github/dependabot.yml`, and the comments beside a version. Look into the memory with `search_memory` for what was decided on versions. Write down what is held back, each with its source.

### 2. Test the old state

Find the checks of the project and run them before you change anything. Keep the results, the warnings too. Without them you cannot tell later what the new versions broke. A command ends after five minutes, so run long tests in parts.

The sandbox has one version of Python. When the environment of the project cannot be made with it, nothing can be tested. Then change nothing and list everything.

### 3. Measure

```
python ../skills/refresh-dependencies/scripts/versions.py list
```

It takes up to four minutes, and mostly a few seconds. It prints five parts:

1. **Inside the limits:** what the project can take over as it is.
2. **Past a limit:** what is newer and does not fit, with the one who set the limit: the project or another package.
3. **Known vulnerabilities** of the versions of today, with the version that mends them.
4. **Only listed:** images, actions, hooks for commits, languages and Node packages.
5. **Not asked, or without an answer:** each with the reason, such as a package from a private source. Nobody knows whether there is something newer. Say so.

- What can need a decision has a number, through all parts. Keep these numbers in your answer and in every file that you save. Join no two of them, since a person answers by the number. When you take one over, its number falls away and goes to nothing else.
- A remark of the project stands beside its version, and such a version has a number too. The program does not weigh the remark. When it says that the version is held back, leave it alone, also when the new one fits.
- The whole list lies in `../temp/refresh-dependencies/versions.md` afterwards. Read it when the short one says that more is there.
- The program changes nothing in the repository. It sends the names and versions of public packages, and nothing else. What the repository itself is called or builds goes to nobody.
- When it says that no source answered, there is nothing to measure with. Stop and say so.

### 4. Take over what lies inside the limits

1. Run `uv lock --upgrade` in the folder of the lock file. Hold a package back by naming its version of today:

   ```
   uv lock --upgrade --upgrade-package packaging==23.0
   ```

   The option can stand there several times. Hold back what the project holds back, and every release that is younger than three days, unless it mends a vulnerability.
2. Bring the environment to the new state with `uv sync` and the groups that the project uses.
3. Run the checks again and compare them with step 2. A new warning counts.
4. Commit the lock file by itself.

When a check fails now, find the package that does it. Hold back one half of the packages that moved, then a half of these. Leave the one that fails at its old version and take over the others. Name it in your answer with the message of the check.

A list with exact versions has no limits. The program counts a step inside the same major version as fitting. Look at its first lines before you change it:

- **A program made the list.** Its first lines name the command. Run the same command with `--upgrade`, and hold a package back as above. Do not change the list by hand.
- **A person wrote it.** Change the versions in it.

### 5. Take over what your task allows beyond that

A new major version or a raised limit gets a commit of its own, and the checks run after each one. Mend the code where the new version needs it. A version can stand in several places, so search for the old one afterwards.

### 6. Print what moved

```
python ../skills/refresh-dependencies/scripts/versions.py moved <the commit you began with>
```

The program compares that commit with the files as they lie there now, and prints a table. The whole table lies in `../temp/refresh-dependencies/moved.md`. Use it for your answer. Do not write a table from memory.

## Your answer

- **What moved,** as the table shows it. When it has more than 20 rows, save it and name the most important ones: `save_result` takes the path `refresh-dependencies/moved.md`, the place `temp` and a name such as `dependencies-2026-12-30.md`. A shorter one stands in your answer whole and is not saved.
- **What needs a decision,** each with its number: the version of today and the newest one, what holds it, the page that the program names, and your advice in one sentence. One answer of a person can then settle all of them. You cannot read the release notes here. Say so, and do not guess what stands in them.
- **What is held back,** each with its number and its source.
- **What is only listed,** since it cannot be tested here.
- **Known vulnerabilities that stay.**
- **What was not asked.**
- **The checks** before and after. Say what they do not show. Tests that use no network stay green when a service on the other side changed.

Do not ask on the way. The decisions stand in your answer, and a person can hand them back to this thread as its next task.

When you learned why a version is held back and no file says so, mark it as a point: of the kind decision when a person decided it, of the kind fact when a check showed it. The next refresh then finds it.

## What the program does not see

- A version inside of a command, such as `pip install ruff==0.5.0` in a file for images, and one in the settings of an action, such as `python-version: "3.12"`. Look for them with `grep` and list them without a newest version.
- The lock file of another tool, such as `poetry.lock`. It names the file and does not read it.
- Known vulnerabilities of images and of languages.
- A private source that no file of the repository names. The program then asks the public one for that name.
- An image that a pipeline or a person builds, and no service in a file for Compose. The program then asks the public registry for that name.

## Traps

- `uv lock --upgrade` stays inside the limits and says nothing of what lies past them. The program lists both.
- An image can be built anew under the same tag. The program compares the checksum when the file names one.
- An action can stop to move the tag of its major version. `@v7` then stays old. The program says so.
- Who changes a version that stands beside a checksum or a commit has to change both. The program prints the new one.
- A new version can leave every result as it was and print a warning at each call. Compare the output, not only the results.
- A new major version of a database changes its data. That is a task of its own and no part of a refresh.
- A release that is younger than three days can be taken back by its author. The program marks it where the source says it.
