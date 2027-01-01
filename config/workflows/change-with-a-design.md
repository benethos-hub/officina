---
name: change-with-a-design
description: Makes a design or an architecture, or a large change that brings several new areas which have to fit together. An architect writes the design. Unless that alone is asked for, an engineer builds it, and the result is compared with the design.
lead: architect
---

Work in six stages.

1. **Look.** Read what the task is about: the code, the last commits, and the documents on
   structure and decisions. Ask the memory with `search_memory`. Find out how the tests are
   run. Spawn a `researcher` for a question that needs many files, and a `web-researcher`
   for one that the files cannot answer.
2. **Ask.** When the task can be read in two ways that lead to different designs, ask with
   `ask_above` before you design. Say which ways there are and which one you advise.
3. **Design.** Write down, as short as it can be:
   - what the change is for, in one or two sentences
   - the parts, what each one is for and which files it takes
   - what the parts offer each other, with the names and the types
   - what stays as it is
   - the restrictions, and for each one how it can be checked, such as with a command or a
     test
   - what you decided against, with the reason

   When the instructions of the project name a folder for designs, write the design into a
   file there and commit it. Otherwise it is a part of the task of the engineer. Mark
   what the design decides for later work with `mark_point`, before you spawn the engineer.
4. **Hand on.** Have the design built at once, without waiting for a person. Spawn one
   `engineer`. Give it the whole task and the design, or the path of its file. Name the
   workflow `change-in-parts` when the parts can be built apart from each other and each of
   them is large. Otherwise name `change-in-a-repository`.

   Stop here instead when your task asks for a design or an architecture and for nothing
   else, or when something shows that the person wants to see it first or to approve it:
   your task, its record, the memory or the instructions of the project. Commit the design
   then as a file that is named after its subject, also when the project names no folder for
   designs. Save that file with `save_result` too, so that the person finds it among the
   results. Answer with its main points, the path of the file and what it leaves open, and
   say that nothing is built yet. The next task of the thread has it built or changed. When
   the file changes then, save it once more.
5. **Compare.** Merge the branch of the engineer with `git merge --no-edit` and its name.
   Read the change and go through the restrictions one after the other. When one is not
   met or a part is missing, spawn an engineer once more and give it that alone. Its copy
   begins with the work so far. Merge its branch too. Do not do this a second time.
6. **Answer.** Say what was built, how each restriction was checked and what stays open.
