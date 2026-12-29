# The ninth slice

Written 2026-12-29. This file is the design of the ninth slice of
agent-xt: compacting the history of an agent that works for long.
It is a proposal. Nothing of it is built. It builds on the display
of the use of a context, which is ordered, and on the memory of an
agent in [SEVENTH_SLICE.md](SEVENTH_SLICE.md), which is a proposal
too. [IDEAS.md](IDEAS.md) holds the ideas of the project, and
[CLAUDE.md](../CLAUDE.md) what is decided.

Only [section 1](#1-what-is-decided) lists decisions. Everything after
it is a proposal for this slice. It is not a decision for the project.
[Section 11](#11-choices-of-this-design) lists the choices that this
design made on its own. [Section 12](#12-open-points) lists what is
open.

**Contents**

- [1. What is decided](#1-what-is-decided)
- [2. Where the system stands](#2-where-the-system-stands)
- [3. What the slice does](#3-what-the-slice-does)
- [4. What it leaves out](#4-what-it-leaves-out)
- [5. When a history is compacted](#5-when-a-history-is-compacted)
- [6. What happens at a compaction](#6-what-happens-at-a-compaction)
- [7. The mark and the store](#7-the-mark-and-the-store)
- [8. What the page shows](#8-what-the-page-shows)
- [9. How it meets the console and the memory](#9-how-it-meets-the-console-and-the-memory)
- [10. Known limits](#10-known-limits)
- [11. Choices of this design](#11-choices-of-this-design)
- [12. Open points](#12-open-points)

## 1. What is decided

From [CLAUDE.md](../CLAUDE.md), as far as it touches this slice:

- A run survives a restart.
- The agents of one tree share a memory.
- What a console carries from its earlier runs is summarized and
  not cut. What matters goes into the memory before.
- An agent reaches a Claude model with the protocol of Anthropic,
  through the gateway. The cache of the provider is switched on for
  these requests.
- The model gateway stays replaceable, and the system must also
  work without one.

Directions given on 2026-12-29 that are not decided:

- A compacted history does not take the place of the whole one. A
  mark of the compaction is stored in the history and holds the
  summary. Everything before the mark stays stored and stays visible
  on the page. The model gets the content of the mark and what came
  after it.
- A history is compacted by the use of the context of its agent.
- The important parts go into the memory first, then the history is
  compacted. Compacting starts by itself at a set share of the
  context.

## 2. Where the system stands

- An agent works in turns. Between two turns its history is stored
  at the server as steps. A step is added and never changed.
- Each request to a model sends the whole history of the agent.
  Nothing shortens it.
- In a run of 2026-12-29 one engineer sent 1.35 million input tokens
  in about 36 requests. Its last prompts had about 75,000 tokens.
- The three Claude models in use have a context window of one
  million tokens. The small one costs five times as much once a
  prompt passes 100,000 tokens. So the price sets the mark for it,
  long before the window does.
- With the cache of the provider a request pays a small part of the
  price for what the request before it already sent. The cache lives
  five minutes after its last use.
- The installed version of the framework holds parts for compacting.
  They were read in its code and not tried.
  - One part asks for a compaction before a request, when the
    estimate of its tokens passes a share of the window or a fixed
    number.
  - A hook takes the way of compacting. One ready part uses the way
    of the provider. It should apply to Claude models on the
    protocol of Anthropic.
  - A part of a message stands for the mark. The result of a
    compaction says from which message on the history was kept as it
    was.
  - A request that is too large for the window is compacted and
    asked again.

## 3. What the slice does

1. An agent whose prompt passes a set number of tokens compacts its
   history before its next request.
2. Before that, the agent writes what matters into its memory.
3. A model writes a summary of the history up to that point.
4. The summary is stored as a mark in the history. Nothing before it
   is removed.
5. The agent goes on with its instructions, its task, the mark and
   the newest part of the history.
6. The page of a run shows the mark as a line of its own.
7. A person can ask for a compaction of an agent that waits.

## 4. What it leaves out

- A search in the part of a history that lies before a mark.
- A summary by a model other than that of the agent.
- A largest output for one answer and a setting for thinking. Both
  are open with the user and belong to no slice yet.
- The conversation of a console across its runs. Section 15 of
  [FIFTH_SLICE.md](FIFTH_SLICE.md) holds that.

## 5. When a history is compacted

- The mark is a number of tokens for each entry in the table of
  models of a worker. It is compared with the tokens of the newest
  request of the agent, which is the number that the page shows as
  the use of its context.
- The default for the small model is 80,000 tokens, below the mark
  at which its price rises. The default for the other models is
  150,000 tokens.
- An entry can name a share of the window in place of a number.
- The framework's part that asks for a compaction does the
  comparing. It gets the number from the entry.
- An agent does not compact in the middle of a step. The moment is
  before a request, when every call of the answer before it has its
  result.
- A person can ask for it, for an agent that waits or works. The
  request takes a few words on what to keep. It takes effect before
  the next request of that agent.
- A request that the provider refuses as too large is compacted and
  asked again. That is the net below the mark.

## 6. What happens at a compaction

In this order:

1. **Memory first.** The agent gets one request with its whole
   history and the instruction to write into its memory what later
   work needs. It uses the tools of the seventh slice. With the
   cache this request costs little. Until the seventh slice is
   built, this step is left out.
2. **The summary.** The model of the agent gets the same history
   and a fixed instruction of this system. It writes what the task
   is, what was done, what was decided and why, which files were
   changed, what failed, what is open and what the next step is. A
   question that a person or a parent still has to answer stands in
   it in its own words.
3. **What stays as it is.** The instructions of the agent and its
   task stay whole and are not summarized. The newest part of the
   history stays too: the request that is answered next, the answer
   before it and the results of its calls.
4. **The mark.** The summary is stored as a mark, as section 7
   says.
5. **Going on.** The next request holds the instructions, the task,
   the mark and the part that stayed.

The summary has a limit of 8,000 characters. The model is told the
limit. A longer one is asked again once, shorter. No text is cut by
the system.

A person's words on what to keep are added to the instruction of
step 2.

## 7. The mark and the store

- A mark is a step in the stored history, like a request or an
  answer. It holds the summary, the count of tokens before and
  after, what the compaction cost and its number in the history.
- The steps before a mark stay stored. They are no longer sent to a
  model.
- A worker that begins a turn reads the history from the newest
  mark on, together with the instructions and the task. So a turn
  after many marks is as cheap to begin as one after the first.
- A second mark is written from the first mark and what came after
  it. The first one stays stored and visible.
- An event tells the server of a compaction. The contract of the
  events grows by it.
- The first request after a mark writes the cache anew, since the
  beginning of the prompt has changed. The requests after it read
  it again.
- When the model fails at the summary, the history stays as it was.
  The agent goes on without a mark and tries again at its next
  request. After three failures in a row the agent fails with a
  reason that names the cause.

## 8. What the page shows

- The page of a run shows a mark as one line in the course of the
  agent, with the summary to open and the tokens before and after.
- Everything before the mark stays on the page as it was.
- The use of the context of the agent falls with the mark. The
  display of it is ordered apart from this slice.
- An agent that waits or works has a control to compact it, with a
  field for what to keep.

## 9. How it meets the console and the memory

- A console carries summaries from run to run. That is section 15
  of the fifth slice. Inside one run a coordinator is an agent like
  any other, and its history is compacted as this slice says.
- A mark is not memory. It belongs to the history of one agent and
  nobody else reads it. What others need goes into the memory, in
  step 1 of a compaction or at any time before.
- The memory of an ended agent goes to its parent as an archive.
  The marks of its history stay with its stored steps.

## 10. Known limits

- A summary drops details. An agent after a mark can ask for
  something that it already knew. The files of its working copy and
  its memory are what it can read again.
- A summary is written by a model. It can be wrong, and the agent
  takes it for true.
- The mark for the small model follows a price that the provider
  can change.
- The first step, memory first, depends on a slice that is not
  built.

## 11. Choices of this design

1. The mark is a number of tokens for each entry of a model, not one
   share for all.
2. The numbers: 80,000 tokens for the small model, 150,000 for the
   others, 8,000 characters for a summary.
3. The model of the agent writes the summary, with an instruction of
   this system. The way of the provider is not used.
4. The task and the instructions are never summarized.
5. A worker reads a history from the newest mark on.
6. A person can ask for a compaction. An agent cannot ask for its
   own.
7. A failed summary does not stop the agent before the third time.

## 12. Open points

1. Whether the way of the provider takes the place of the summary
   of this system for Claude models. It is less code. It is bound to
   one provider and to a part that is not final there.
2. Whether a small model writes the summary. It costs less and it
   has not seen the work.
3. Whether an agent gets a tool to read a part of its history
   before a mark.
4. Whether an agent can ask for its own compaction, such as before
   a large piece of work.
5. Whether the lifetime of the cache is raised for agents whose
   answers take longer than five minutes.
6. Whether the numbers are right. They follow one run.
7. Whether a person can correct the summary of a mark.
