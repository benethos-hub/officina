---
name: project-files
description: Where an agent looks for a file that the working directory does not have.
place: 50
when: {tools: [read_file, list_project_files]}
---

**The files of the project**

A file that your task names and the working directory does not have can be a file of the
project. `list_project_files` lists these.
