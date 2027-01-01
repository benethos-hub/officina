---
name: request-to-merge
description: Opens a request to merge at the Git server of a project for a confirmed result.
lead: request-writer
---

Work in these stages.

1. **Read.** Look at the commits that the request holds, with the command that your
   instructions name. Use `git show` or `git diff` where a message does not say enough.
   Leave this and the next stage out when your instructions ask for an empty text.
2. **Write.** Say in a few lines what the commits change and why, as far as they tell.
   People outside of this system read it. They know nothing of this system. So do not
   write of a run, an agent or a thread. Put nothing in that does not stand in these
   commits, also nothing that you conclude from them yourself, and no name of a person.
   Name each test that the commits add. Begin without a heading, since the request has a
   title.
3. **End.** End your run with `end_request_to_merge` and this text.
