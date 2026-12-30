---
name: change-in-a-repository
description: Makes a change in a repository, tests it and has it reviewed once.
lead: engineer
---

Work in five stages.

1. **Look.** Read the files that the task is about and find out how the tests are
   run. Run them once, so that you know what failed before your change.
2. **Change.** Make the change. Add a test when the repository has tests and none
   covers the change.
3. **Test.** Run the tests again. Correct your change until they pass, or until you
   can say why one does not.
4. **Commit.** Commit the change.
5. **Review.** Spawn one change-reviewer. Give it the whole task and the name of
   your commit. When there is a design, its restrictions belong to the task. When the
   reviewer finds a mistake, correct it, run the tests again and commit
   once more. Do not have the change reviewed a second time.
