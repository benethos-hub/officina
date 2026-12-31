# The ninth slice

Written 2026-12-29, changed 2026-12-30. This file is the design of
the ninth slice of Officina: compacting the history of an agent that
works for long. It is built. It builds on the memory of an
agent in [SEVENTH_SLICE.md](SEVENTH_SLICE.md), which comes before it. [IDEAS.md](IDEAS.md) holds the ideas of the project,
and [DECISIONS.md](DECISIONS.md) what is decided.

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
- [9. How it meets the console, the memory and the skills](#9-how-it-meets-the-console-the-memory-and-the-skills)
- [10. Known limits](#10-known-limits)
- [11. Choices of this design](#11-choices-of-this-design)
- [12. Open points](#12-open-points)

## 1. What is decided

From [DECISIONS.md](DECISIONS.md), as far as it touches this slice:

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
- The page shows how much of its context an agent uses.
- Since 2026-12-30 an agent marks points, decides on the points of
  the agents below it and loads skills. Its first message holds what
  the memory has for it. For a coordinator it also holds how the
  threads stand and which points are offered. The server works that
  out when the agent begins.
- Fixed code of the worker looks through the whole history of an
  agent. It finds there when the agent began, which files it saved
  and fetched, whether it was reminded of files and points at its
  end, and what it used.
- An agent whose model can see gets at most 20 pictures. A stored step
  names a picture and does not hold it. The worker prepares it again
  for a later turn, and it counts in every request from then on.

**The thinking of a Claude model.** The documentation of the provider
was read on 2026-12-30. Its addresses are in [IDEAS.md](IDEAS.md),
section 17. It says this of the three models in use:

- Their thinking is tied to what came before it: the instructions,
  the tools and every earlier message. When one of these changes,
  the two larger models refuse a request that sends that thinking
  back. The small one can refuse it.
- When a program writes a summary itself, the thinking of an answer
  that is kept after it no longer holds. A summary and the next
  instruction in one message, with nothing older behind it, is fine.
- The provider can write the summary. The thinking of the answers
  after it then holds. That way is not final there.

**Tried on 2026-12-30** through the gateway, with the small and the
largest model. Each time it was one short talk with thinking in it.

- After a change of the instructions no error came back. The gateway
  takes the refusal itself. It removes all earlier thinking from the
  request and asks once more. So the agent goes on, and nothing says
  that its thinking is gone. That thinking stays in the history, so
  each further request of the agent is refused and asked again too.
- When the change stood behind the talk, the earlier thinking still
  counted, and both models followed the change.

**A compaction, tried on 2026-12-30** through the gateway, with the
small Claude model and with an open model, `qwen4-35b`. An agent read
eight files, about 44,000 tokens. Then it got the two instructions of
[section 6](#6-what-happens-at-a-compaction), and it went on behind
its summary. Each case ran once.

- At least 96 % of the input of a compaction came from the cache.
- Both models used the tools of the memory alone. Their summaries had
  2,600 to 3,300 characters and held every number that was asked for.
- With both instructions in one message neither model marked a point.
  With two messages both did.
- Every answer behind a summary was right. The open model looked at a
  few lines again. The small Claude model read all files again, since
  its task said to read them all.
- A second trial said in plainer words that what the summary calls done
  is done. Then neither model read a file again, with a mark after five
  files and with one after all eight. The next request sent 5,600 tokens
  with the small Claude model, where the one before the mark had sent
  46,600. With the open model it was 4,500 after 46,800.
- An agent that can end by a tool alone wrote its summary in words, and
  the cache held. That was tried with the small Claude model alone.
- The way of the provider passed the gateway. A readable summary came
  back, together with the newest answer and its results.

**The built slice, tried on 2026-12-31** with the same two models. An
agent of the type `reader` read ten reports of about 115,000 characters
together, in a run of the server. One report corrected an earlier one.
Then it opened a file with ten questions. Five of them asked for what
the task had not named. The limit was 20,000 tokens. Each model ran once.

| | Small Claude model | Open model |
|---|---|---|
| Compactions | 2 | 2 |
| Size when they began | 29,397 and 26,624 tokens | 22,231 and 22,778 tokens |
| Input of the first request behind them | 6,502 and 6,898 tokens | 5,274 and 5,993 tokens |
| Lines of the table that are right | 9 of 10 | 10 of 10 |
| Answers that are right | 8 of 10 | 10 of 10 |
| Of these, after a second look | 2 | 0 |
| Reports read twice before the questions | 0 | 0 |
| Points marked in the memory | 1 | 9 |
| Cost | 0.016 dollars | 0.014, in the prices of its provider |

- Every value that a summary held was the one that the agent had read.
- The small Claude model did not take over the correction. It had seen
  it, it marked it as a conflict, and its second summary said to keep
  the old number. It then read the first report again and did not find
  the new number there. Its two wrong answers follow from this one
  decision. Nothing was forgotten.
- It answered in English, though the task and both summaries asked for
  German. The open model answered in German, apart from its first
  sentences.
- The summary of the open model held details that the task had not named.
  The small Claude model left them out on purpose and looked them up.
- Both opened the questions after the tenth report, as the task said.

**The framework.** The installed version was read. Only the last of
these ways was tried, with a stand-in for a model.

- A hook takes a way of compacting. One ready part uses the way of
  the provider.
- A part of a message stands for a summary. It is sent to every
  provider in a frame that says what it is.
- When a provider refuses a request because of old thinking, the
  framework asks once more without it.
- A part of the instructions can be marked so that a change of it is
  added behind the history. The first text stays at the front. The
  history itself holds what stood there, so this works after a
  history was stored and read again. The framework notes the first
  text and each change in the request while it sends it. So the
  worker stores them together with the answer.

## 3. What the slice does

1. An agent whose context passes a set size compacts its history
   before its next request.
2. The agent first writes what matters into its memory. Then it
   writes a summary.
3. The summary is stored as a mark in the history. Nothing before it
   is removed.
4. The agent goes on with its instructions, its task, what persons
   wrote to it, the summary, the list of its own points and the
   names of the skills that it loaded.
5. The page of a run shows the mark as a line of its own.
6. A person can ask for a compaction.

## 4. What it leaves out

- A tool that reads the part of a history before a mark.
- A summary by another model than that of the agent.
- The way of the provider.
- An agent that asks for its own compaction.
- A person who corrects a summary. A person can write to the agent.
- The conversation of a console across its runs. Section 15 of
  [FIFTH_SLICE.md](FIFTH_SLICE.md) holds that.
- The talk of a chat. [ELEVENTH_SLICE.md](ELEVENTH_SLICE.md) folds
  it in a way of its own.

## 5. When a history is compacted

- The limit is a number of tokens for each entry in the table of
  models of a worker. An entry can name a share of the window in its
  place.
- The default for the small model is 80,000 tokens, below the size
  at which its price rises. The default for the other models is
  150,000 tokens. A default is at most 70 % of a context window that
  is known. A share needs a window that is known.
- It is compared with the tokens of the newest request and its
  answer, together with an estimate of what came since. A large
  result can so not jump over the limit unseen. A picture counts there
  with one token for each of its fields of 28 by 28 pixels, and not
  with the size of its data.
- The moment is before a request, when every call of the answer
  before it has its result. An agent does not compact in the middle
  of a step.
- After a mark the next one comes when the context has grown by at
  least a quarter of the limit. So an agent with a large task does
  not compact before every request.
- A person can ask for it, for an agent that waits or works. The
  request takes a few words on what to keep, at most 1,000
  characters. It takes effect before the next request of that agent.
  An agent that waits is not woken for it.
- Such a wish stays with the agent until its history is compacted or
  that failed. A person can take it back until the agent begins with
  it. A second wish takes the place of the first. When the agent
  ends before, its end says that the wish was not met, as it does for
  a message that nobody read.
- A lost worker does not lose the wish. The next one begins with it
  again.
- The words on what to keep last longer than the wish. Every later
  summary of the same agent is asked to keep the same, also one that
  the limit brings. The next wish that is met takes their place. One
  without such words takes them away. They end with the agent.
- A wish is also met when there is little to compact. It is refused
  for an agent that did nothing since its beginning or its last
  mark.
- A request that the provider refuses as too large is compacted and
  asked again. That is the net below the limit. When the newest
  results alone made it too large, the summary is written without
  them, and the mark names the calls that they belong to.

### What stays the same between two marks

- The history only grows. Nothing in it is changed or left out.
- An agent keeps the instructions of its first turn. When those of
  its project change meanwhile, the new ones are added behind its
  history at its next turn, in the way of the framework. After a mark
  they stand at the front again.
- The tools of an agent come from the worker that takes it on. After
  an update a tool can be described in other words. The two tools for
  skills come and go when a person changes the skills of the project
  so that the agent has its first or its last one. The thinking before
  such a change is lost. The gateway asks again without it, and
  without a gateway the framework does.

## 6. What happens at a compaction

In this order:

1. **Memory first.** The agent gets its whole history, with an
   instruction of this system as the last part. It marks what later
   work needs and what it did not mark yet, with the tools of the
   seventh slice. A coordinator writes its notes. The other agents
   keep none.
2. **The summary.** Then it answers with a summary. It says what was
   done, what was decided and why, which files were changed, which
   commands matter, what failed, what the newest results say, what
   is open and what comes next. What stands in a file or in a result
   is written as what that source says, and not as something a
   person asked for.
3. **What stays whole.** The instructions of the agent, its first
   message with the task, what persons wrote to it since, and each
   question that it asked the level above with its answer. The
   system puts them in front of the summary, so no model has to
   repeat them. Of the messages and of the answers the newest stay, up
   to 100 of each and 50,000 characters. The agent is told how many
   older ones there are, so that its summary holds them.
   The first message is put together anew, in the same way as at the
   beginning of the agent. The task, the record of earlier runs, the
   talk of a console and its notices are the same then. What the
   memory has for the agent, which attachments its project has, how
   the threads stand and which points are offered is as it is now.
   Behind the summary stand the points of the agent, each with its
   first line. Behind that stand the points of the agents below it on
   which it did not decide yet. Then come the names of the skills
   that it loaded, with the words that it can load one again.
4. **The mark.** This one message is stored as a mark, as section 7
   says.
5. **Going on.** The next request holds the instructions, the tools
   and this message. No answer and no result from before is kept
   word for word. Its thinking would no longer hold, and a result
   without its call is not valid. So no picture is kept either. The
   summary says what the agent saw in it, with the name and the
   version of the file. The agent can open it again, and the count of
   its pictures begins anew.

Both the first and the second step go through the usual tools and the
unchanged history. So the cache holds, and the request costs little. A
call of a tool that does not belong to the memory is answered with the
words that it comes after the summary. The two steps take at most six
requests.

The summary has a limit of 8,000 characters. The model is told the
limit. When it is longer, the model is asked once more for a shorter
one. That one is taken up to 16,000 characters. No text is cut by the
system.

A person's words on what to keep are added to the instruction. For an
agent whose type keeps no memory the first step and the list of points
are left out.

**When it fails.** The history stays as it was, and the agent goes on.
It tries again when its context has grown by a tenth of the limit. An
event says why it failed and at which size it tries again. A person
who asked learns it there. An agent fails only when its model refuses
a request as too large and no summary comes about.

A worker that is lost on the way leaves no mark. The next one begins
the compaction again, and what was marked stays. So the requests of a
compaction can stand in the history without a mark behind them. What
came last counts: a request for a compaction, a mark or a failure.

## 7. The mark and the store

- A stored step says what it is: a message of the conversation, a
  message that belongs to a compaction, or a mark. The server knows no
  more of it. A worker that reads a history leaves out what belongs to
  a compaction without a mark behind it.
- A mark is a step in the stored history with a number, like a
  request or an answer. It holds the message that the history begins
  with from then on, the summary on its own, the size of the context
  before it, what the compaction cost, who asked for it and the
  words on what to keep. It also names the messages of persons, the
  points and the skills that the agent goes on with, and the calls
  whose results were left out.
- A mark also holds what fixed code would look for in the steps
  before it: when the agent began, which files it saved and fetched,
  which version of each file it knows, whether it was reminded, and
  how many requests and tokens it used. A second mark adds its part to
  that of the first.
- Without the known versions an agent could not save its own file anew
  after a mark. A save over a version that the agent does not know is
  refused.
- The cost holds the requests, the tokens in, how many of these came
  from the cache, and the tokens out. Without the part from the cache
  a compaction looks far more expensive than it is.
- The size after a mark is no part of it. The next answer says it,
  and an event is never changed.
- The steps before a mark stay stored. They are no longer sent to a
  model.
- The server says what an agent begins with now: the day, the memory,
  the state of its console, the messages of persons and the answers
  from above. The task and the texts of its type stand in the briefing
  of the turn.
- A worker that begins a turn reads the history from the newest
  mark on. So a turn after many marks is as cheap to begin as one
  after the first.
- A second mark is written from the first one and what came after
  it. The first one stays stored and visible. What stays whole is
  taken over and not summarized.
- The requests and the tokens of an agent are counted across its
  marks. The cost of a compaction counts too.
- An event tells the server of a compaction, another one that it
  failed, and a third one that an agent ended before a wish was met.
  The first names the messages of persons, the answers from above, the
  points and the skills that the agent goes on with. It names at most
  20 calls in one list.
- A request to a model says what it is for when it belongs to a
  compaction: the points, the summary or a shorter summary. So the
  page can say what the agent does, and it does not show the summary
  twice.
- With each answer a worker sends the size at which this agent
  compacts next. It alone knows the limit, the distance after a mark
  and the one after a failure. The page does not work it out.
- The first request after a mark writes the cache anew from the
  first message on. The requests after it read it again.

## 8. What the page shows

- The page of a run shows a mark as a line across the course of the
  agent, with the size of the context before it and after it. It
  shows under every filter. Opened, it holds who asked for it and
  with which words, the summary, what stays word for word, the points
  and the cost.
- The requests of a compaction show as requests, so nobody wonders
  what the agent does.
- Everything before the mark stays on the page as it was.
- The use of the context is a bar that ends at the size of the next
  compaction. Beside it stands what the model could take. It falls
  with the next answer.
- An agent that waits or works has a control to compact it, with a
  field for what to keep. It says that a wish waits, and takes it
  back.
- The fold of the talk in a console is drawn in the same form. For a
  person both are the same thing.

## 9. How it meets the console, the memory and the skills

- A console carries summaries from run to run. That is section 15
  of the fifth slice. Inside one run a coordinator is an agent like
  any other, and its history is compacted as this slice says.
- Between two runs a console has no agent. What a person means by a
  compaction there is the fold of the talk. The same control asks for
  it, with the same field. The server then enters the run that folds,
  also when the summaries are short. It needs one that was not folded
  yet. That run carries who asked for it and the words on what to
  keep, and its mark shows both.
- A mark is not memory. It belongs to the history of one agent and
  nobody else reads it. What others need goes into the memory, in
  step 1 of a compaction or at any time before.
- The memory of an ended agent goes to its parent as an archive.
  The marks of its history stay with its stored steps.
- An agent whose type keeps no memory begins with the summary.
- An entry that a person blocked or changed since the agent began is
  not in its first message after a mark, or stands there in its new
  words. Before a mark an agent keeps what it began with.
- The instructions of a skill can be long. They are not taken over and
  not summarized. An agent that still needs the skill loads it again.
  Its files are in the workplace all the time.

## 10. Known limits

- A summary drops details. An agent after a mark can ask for
  something that it already knew. The files of its working copy and
  its memory are what it can read again.
- A summary is written by a model. It can be wrong, and the agent
  takes it for true.
- The thinking of an agent before a mark is gone for it.
- A summary can carry on a wish that stood in a file or a result, as
  if a person had it. The instruction speaks against that and does
  not prevent it.
- The words of an entry that a person blocked since can live on in a
  summary. The agent read them before.
- An agent can go on without a skill that it still needs, when it does
  not load it again.
- An agent that needs a picture again after a mark opens it again and
  pays for it again. When the file was removed since, only the words of
  the summary are left.
- The size is looked at before each request. One answer can ask for
  many results, so a history can be far above the limit when it is
  compacted. In a trial with a limit of 20,000 tokens it had 29,397.
- The number for the small model follows a price that the provider
  can change.

## 11. Choices of this design

1. The limit is a number of tokens for each entry of a model, or a
   share of its window.
2. The numbers: 80,000 tokens for the small model, 150,000 for the
   others, 8,000 characters for a summary.
3. The model of the agent writes the summary, with an instruction of
   this system. The way of the provider is not used, and it stays
   possible for later. This way works with every model.
4. The instructions, the task and the words of persons are never
   summarized.
5. Nothing else is kept word for word. The design of 2026-12-29 kept
   the newest answer with its results. The thinking of that answer
   would not hold.
6. A worker reads a history from the newest mark on.
7. An agent keeps the instructions of its first turn until a mark.
8. A person can ask for a compaction. An agent cannot ask for its
   own.
9. A failed summary does not stop an agent.
10. A wish of a person waits at the agent. There is one at a time.
11. The worker says at which size an agent compacts next. The page
    takes the size after a mark from the next answer.
12. A person can ask for the fold of a talk in a console, with the
    same control.
13. The first message is put together anew at a mark and not taken
    over. So what the memory has for the agent is up to date.
14. The skills that an agent loaded are named and not kept.
15. A mark holds what fixed code needs from the steps before it. The
    other way would be to read the whole history at each turn.
16. A picture does not stay in the context after a mark. An agent has
    room for 20 new ones then.

## 12. Open points

1. Whether the numbers are right. They follow one run and one price.
2. Whether the way of the provider is used for Claude models later.
   It keeps the thinking of the newest answers, and it passes the
   gateway. It is bound to one provider and to a form that is not
   final there.
3. Whether the lifetime of the cache is raised for agents whose
   answers take longer than five minutes.
