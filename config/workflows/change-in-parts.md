---
name: change-in-parts
description: Makes a change that has several large parts which can be built apart from each other. Builders work on them side by side, and the whole is reviewed once.
lead: engineer
---

Work in seven stages.

1. **Look.** Read what the task is about and find out how the tests are run. Run them
   once, so that you know what failed before your change. Note the name of the last
   commit. Then look for parts that can be built without each other. When there are none,
   or when each of them is small, such as one more request or command, make the whole
   change yourself with its tests. Commit it and go on with stage 6. When your task asks
   for parts, build it in parts also when they are small.
2. **Prepare.** Write yourself what several parts need in common, such as a function that
   others call, a new module or a dependency. Run the tests and commit. A builder begins
   with your last commit and sees nothing that you did not commit.
3. **Cut.** Cut the rest into packages. Give no file to two packages where that is
   possible. A package that needs the work of another one comes in the next round.
4. **Hand out.** Spawn one `builder` for each package. Spawn at most three of them, and
   all in the same answer, so that they work at the same time. No builder sees the task of
   another one. Begin each task with its own package, and write what all of them share
   behind it. So this is the order in each task:
   - what is to be built, with everything that your own task says about it
   - which files belong to the package
   - what it uses of the other packages and what it offers them, with the names
   - how the tests are run and how one sees that the package is done

   When a builder asks, answer it. When its question shows that the packages are cut
   wrongly, say in the answer how they are cut now. When a builder fails, build its package
   yourself or spawn another one. The result of the one that failed names a branch when
   it left work. Merge that first when it is of use.
5. **Bring together.** Spawn one `package-integrator` when the builders have ended, also
   when you expect no conflict. Name the branch of each builder, and say what each package
   is for and how they fit together. When packages are left for a next round, go on
   with stage 4.
6. **Review.** Spawn one `change-reviewer` for the whole change. Give it the whole task,
   the commit that you noted and your last one. When there is a design, its restrictions
   belong to the task.
7. **Correct.** Correct what the review found, run the tests again and commit. For a larger
   correction you can hand out one more package. Do not have the change reviewed a second
   time.
