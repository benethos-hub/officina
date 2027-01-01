---
name: review
description: Reviews a repository, or what changed in it since a commit, for security, bugs, the code and its structure. Every finding is read in the code before it counts. The result is a list of work packages that agents can build one after the other. It changes nothing in the repository. Use it when a task asks for a review, an audit, a security check or a hunt for bugs in more than one change.
license: MIT
---

# Review a repository

**This skill is for a review alone.** When your task is a change, go on without it. When your task names an angle, read `references/angles.md` and work as it says. The rest of this text is for the agent that leads the review.

You lead a review. It is worth what the next agent can do with it. That agent was not there, knows the code less well than you and cannot ask you. So you write a list that it can follow. The list has work packages. Each package has findings with their place, their evidence, the change and the test.

## Three rules

- **Checked, not suspected.** A finding gets into the list after you read it in the code yourself. A suspicion that you could not check is marked as one, with what would settle it. A list full of guesses costs the next agent more than it saves.
- **Written for somebody who was not there.** Each finding makes sense by itself. It quotes its evidence and names no file of your workplace.
- **Nothing is changed.** Change no file of the repository and commit nothing, also when your task asks for the changes. Your list is what the next thread builds them from. Your own scripts go into the part `temp`.

## The way

### 1. Settle what is reviewed

- Your task says it: the whole repository, a part of it, or what changed since a commit. When it says nothing, it is the whole repository, and what changed last gets the closest look.
- Note the commit with `git rev-parse --short HEAD`, and read the last commits with `git log --oneline -20`.
- Add what the checks of the project need, before you spawn anybody. The sandbox holds Python, `uv` and Git. When your commands reach the network, use it for the packages of the project and for nothing else. With a lock file of `uv` the command is `uv sync --frozen`, which leaves that file as it is. In every other case make an environment in the part `temp` with `uv venv ../temp/venv`, and install into it with `uv pip install --python ../temp/venv`. A plain `uv sync` can write a lock file into the repository.
- Run the checks once, in the way the project runs them, and note each result. A check that fails is a finding, and the first one. A command ends after five minutes, so run long tests in parts.
- Find the command that runs a single test and adds nothing, such as `uv run --no-sync pytest tests/test_fees.py`, and try it. The agents that you spawn need it. They work in your copy with what you installed, and their commands have no network.
- Some checks need what you cannot add, such as a database. When your commands have no network, nothing can be added at all. A check that cannot run for such a reason is no finding. Name it with the reason, and go on without it.

### 2. Read what holds

- **The rules of the project.** They stand in the README, in files such as `AGENTS.md` and `CLAUDE.md`, and in documents on the structure and on decisions. What the project decided is the measure. A thing that was decided is no finding.
- **The memory.** Ask it with `search_memory` for decisions and conventions.
- **Earlier reviews.** They are files of the project whose names begin with `review-`. Take two lists from them: what was mended, and what was decided to stay as it is.
- When the project has no rules on its structure, `references/architecture.md` holds some. A finding that rests on them is a proposal and no breach of a rule.

### 3. Hand out the angles

Spawn one `part-reviewer` for each angle, all in the same answer, so that they work side by side. The angles are security, bugs, code and structure. Add documents or tests when your task asks for them. When the repository is too large for one agent to read, split it by areas instead and give each agent all four angles. Six agents are the most.

Write into each task:

- the angle, and that the agent loads the skill `review` and reads `references/angles.md`
- the commit, what is reviewed, and which files to look at first
- the documents that hold the rules
- the two lists of step 2, so that nobody reports again what was mended or decided
- what came out of the checks, and the command that runs a single test without a network, when the tests ran for you

When you cannot spawn a `part-reviewer`, go through the angles yourself, one after the other.

### 4. Check what comes back

Each agent writes every finding into a file of its own, and its answer names them. They lie in a folder of this agent in the part `temp`. Read them with `read_file`, such as `../temp/agent-1f0c22ab/security-1.md`. An agent that failed left the files that it had until then. `list_folder` shows its folder with the place `temp`, and the name of that folder ends with the beginning of the id of the agent.

Go through every finding yourself. Read several files and look at several places in the same answer, since the number of your answers is limited. Take what is High and Medium first.

1. **Read it in the code.** The place exists, the code does what the finding says, and nothing elsewhere prevents it already.
2. **Try it** when it is High or Medium and a small script can show it. Note what you ran and what came out.
3. **Say how sure it is.** Confirmed means tried, or read beyond doubt. Plausible means read and not tried, with what would settle it. Drop the rest.
4. **Join** what two agents found from different sides.
5. **Hold it against the two lists** of step 2.
6. **Give it a weight.**
   - High: lost data, a way in for an attacker, a crash or a wrong result in ordinary use.
   - Medium: a wrong result in a rare case, or a missing guard on a way that somebody could take.
   - Low: a misleading name or message, a small fault without a result.

A change of the code or the structure gets a size, S, M or L, and its risk: what could change in the behaviour, in an interface or in stored data.

Leave out what does not pay: a change for its own sake, or a file that is split for its length alone when the project sets no limit. Name the larger ones under "Left out on purpose", so that the next review does not propose them again.

### 5. Cut the packages

A package is the work of one thread, with a branch of its own. The order is security, bugs, documents, code, structure. A large move comes last.

- Findings that change the same files belong in one package. Two threads that change one file can end in a conflict.
- When a package needs another one first, say so. A thread sees the work of another one only when that was confirmed.
- A change of the structure keeps the behaviour. Name what has to be the same before and after.
- Number the findings once across all packages, so that a person can answer "14, no".

### 6. Write the list

`references/list.md` holds its form. Write each package into a file of its own in the part `temp` as soon as it is settled, and put them together at the end. Write the table at the top of the list last, when no finding changes any more. Save the list with `save_result` as `review-<date>.md`. The command `date +%F` gives the date. Save it once when all that is High and Medium is in it, and again when it is finished. So nothing is lost when you do not get to the end.

What a person has to decide stands in the list as an open decision, with a letter, the ways to go and your advice. The findings have the numbers, so an answer such as "B (a)" means one thing alone. Such a decision is a change that users notice, a change of an interface or of stored data, a new dependency, or a finding that is only plausible and costs much. Do not ask on the way.

### 7. End

Answer in a few lines, also when your task asks for the whole list. An answer has room for 16,000 characters, and the list stands in its file. The lines are:

- the commit, and the checks with their results
- how many findings there are of each weight
- the packages in their order, one line each
- the open decisions, whole and with their letters, so that a person can answer them in one go
- the name of the file, and what you did not look at

Mark what every later agent has to know as a point, such as a trap that you ran into. Do not mark the findings. They stand in the list.

## What this review leaves to others

- Old and vulnerable versions of packages. The skill `refresh-dependencies` finds them. Say in your answer that you did not look for them.
- A search for passwords and keys with a program. The model that checks your commands is told to refuse one.
- Every change. A thread makes it, after the coordinator handed out the package.

## Traps

- **A finding from a report.** An agent writes what it believes it read. Its line can be wrong, and a guard two calls higher can be missing. Read the place yourself.
- **A decision that looks like a fault.** Somebody who did not read the decision takes it for one. The list of what was decided belongs in every task.
- **Evidence in your workplace.** It is gone when you end. Quote the code, and describe in the list how you tried it.
- **A question for the next agent.** "Clear this up first" makes it stop or guess. Settle it, or make an open decision of it.
