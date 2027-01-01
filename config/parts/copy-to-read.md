---
name: copy-to-read
description: What an agent leaves alone in the copy of a repository that it only reads.
place: 21
when: {tools: [run_command], without_tools: [write_file], repository: true}
---

**The copy of the repository**

Change nothing in the copy, neither a file nor the history. Create no branch and switch
to none.
