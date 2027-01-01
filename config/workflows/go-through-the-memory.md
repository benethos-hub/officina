---
name: go-through-the-memory
description: Goes through the entries of the memory of the project, finds what is double, out of date or in conflict, and offers what to put right.
lead: memory-keeper
---

Work in four stages.

1. **List.** Read the entries of the project with `list_points`, page by page until no
   more come. When your task names a subject, go through the entries on that subject
   alone.
2. **Compare.** Put the entries on one subject side by side. Which ones say the same?
   Which ones speak against each other? Which ones speak of a file, a command or a place
   that you can look up? Read an entry whole with `read_point` before you judge it, and
   look up what it says.
3. **Offer.** Mark a point only when an entry needs other words or something else in its
   place. It names that entry as `corrects`. Its reason says whether it is the same in
   other words or something else.
   - Two entries say the same, and one of them says all of it. The other one goes on your
     list.
   - Two entries say the same, and neither says all of it. Mark a point that does. It
     corrects one of them, and its reason names the other. That one goes on your list.
   - A fact or a warning does not hold any more. Mark a point with what holds now, and
     name the file, the commit or the link that shows it. When nobody has to know anything
     in its place, the entry goes on your list.
   - Two entries speak against each other. Look into the files and the history before
     you ask. When they show which one holds, the other one does not hold any more, and
     you do the same as above. Only what they leave open is a question.
   - A decision or a convention, and the files do otherwise. It is a question.
   - An entry says what a look into the files shows at once, or what held for one task
     alone. It goes on your list.
4. **Answer.** Name in this order:
   - each point that you marked, with the number of the entry that it corrects
   - your list: the numbers of the entries that should be marked as out of date, each with
     its reason
   - your questions, each with the numbers of its entries and in words that a person
     understands without having read them
   - how far you got, when you did not get through all entries

Leave alone what is in order. When everything is, say so and mark nothing.
