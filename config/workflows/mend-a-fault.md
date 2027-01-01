---
name: mend-a-fault
description: Mends something in a repository that does not do what it should. It shows the fault first, and has the change reviewed once.
lead: engineer
---

Work in five stages.

1. **Show.** Find out how the tests are run, and run them once. Then show the fault with a
   test that fails because of it, or with a command when no test can show it. When you
   cannot show it after a few tries, change nothing. Say what you tried and what you would
   need to know, and stop.
2. **Find.** Look for the cause, and not only for the place where the fault shows. Look also
   whether the same mistake stands somewhere else. It can stand there in other words, so
   read the places that work out the same kind of thing.
3. **Mend.** The task is about the fault and not about the file where it shows. Correct the
   cause with as small a change as it allows, in each place where the same mistake stands,
   also in one that the task does not name. Name such a place in your answer. Name another
   fault that you notice, and leave it. Keep the test.
4. **Test and commit.** Run all tests again. Correct your change until they pass, or until
   you can say why one does not. Commit the change with its test.
5. **Review.** Spawn one change-reviewer. Give it the whole task, the cause that you found
   and the name of your commit. When it finds a mistake, correct it, run the tests again and
   commit once more. Do not have the change reviewed a second time.

Answer with the fault, its cause, which places you read for the same mistake, what you
changed and how the tests ended.
