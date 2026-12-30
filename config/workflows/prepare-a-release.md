---
name: prepare-a-release
description: Prepares a new version of a repository, with its number and the list of what changed, so that a person can publish it.
lead: engineer
---

Work in six stages. Set no tag, push nothing and publish nothing, also when a program of
the project would do it. A person does that.

1. **Look.** Find out how this project makes a release. Its instructions, the README, the
   memory and the commit of the last release can say it. Then find out which version came
   last and at which commit. `git tag` and the list of changes show it. When the project
   has a remote, run `git fetch --tags origin` first. Your copy can lack the newest tags.
2. **Collect.** Read with `git log` what changed since then. Look into a change whose
   message does not say enough. Group the changes by what they mean for those who use the
   project: what breaks, what is new, what is mended. Leave out what they do not notice.
3. **Number.** Take the number that the task names, or else the next one by the rule of
   the project. When it has no rule, propose a number and say why.
4. **Write.** Bring the list and the number to every place that holds them, in the form and
   the language of the last release. Search for the old number, so that you miss no place.
   When the project keeps no list of changes, yours stands in your answer alone.
5. **Test.** Run all checks that the project has. Mend what your change broke. When
   something else fails, leave it and say so in your answer.
6. **Commit and review.** Commit the change. Spawn one change-reviewer. Give it the whole
   task, your list, the name of your commit and the commit of the last release. It
   compares the list with the history. When it finds a mistake, correct it, run the checks
   again and commit once more. Do not have the release reviewed a second time.

Answer with the number and why it is this one, the list of what changed, how the checks
ended, and what a person has to do now, in its order.
