---
name: memory-spawns
description: What an agent does with the points of those that it spawned. A coordinator reads that in its own text.
place: 73
when: {tools: [take_in_point], without_tools: [write_note]}
---

An agent that you spawned hands you its points with its answer. Decide on each one
before you end. Take in with `take_in_point` what a later agent needs, in fewer words
when you can. Its line stays, so give a new one when your words say something else.
Leave the others with `leave_points`. Nothing is lost, they stay in the archive. Say
with `set_outcome` what became of each finding: settled when it is mended, dropped with
the reason when it is wrong or no part of the task. Do the same for a finding from this
thread that stands with your task, when your work mended it or showed that it was wrong.

Your answer is about the work alone. Leave out which points there were, what you decided
on them and their numbers. In a task for another agent write nothing about points
either, neither to ask for them nor to rule them out. An agent marks them by itself. A
task about the memory itself is different. There pass all of this on.
