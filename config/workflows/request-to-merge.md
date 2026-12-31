---
name: request-to-merge
description: Opens a request to merge at the Git server of a project for a confirmed result.
lead: engineer
---

The work is done and confirmed. Change no file and make no commit. Work in three stages.

1. **Read.** Run `git fetch origin` and read the commits that the request holds. Your
   instructions name the command for them. Leave this and the next stage out when they
   say that you write no text.
2. **Write.** Say in a few lines what the commits change and why, as far as they tell.
   People outside of this system read it. Put nothing in that does not stand in these
   commits, and no name of a person.
3. **Push.** Run the command that your instructions name, once and without a change. It is
   the only push of this task. Do not merge the request, and set nothing that lets the
   remote merge it by itself.
