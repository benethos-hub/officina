# The seventh slice

Written 2026-12-29. This file is the design of the seventh slice of
Officina: the memory and the skills of a project. The slice is built.
[Section 13](#13-what-the-build-showed) says what runs against real
models showed. The README of the server package and the one of the
folder `config` describe the result. The slice follows those in
[FOURTH_SLICE.md](FOURTH_SLICE.md), [FIFTH_SLICE.md](FIFTH_SLICE.md)
and [SIXTH_SLICE.md](SIXTH_SLICE.md).
[PROJECT_LEVEL.md](PROJECT_LEVEL.md) draws the picture that they
belong to. [IDEAS.md](IDEAS.md) holds the ideas of the project, and
[DECISIONS.md](DECISIONS.md) what is decided.

Only [section 1](#1-what-is-decided) lists decisions. Everything after
it is the design for this slice. It is not a decision for the project.
[Section 11](#11-choices-of-this-design) lists the choices that this
design made on its own. [Section 12](#12-open-points) lists what is
open.

**Contents**

- [1. What is decided](#1-what-is-decided)
- [2. Where the system stands](#2-where-the-system-stands)
- [3. What the slice does](#3-what-the-slice-does)
- [4. What it leaves out](#4-what-it-leaves-out)
- [5. Points](#5-points)
- [6. The way up](#6-the-way-up)
- [7. The memory of a project](#7-the-memory-of-a-project)
- [8. Keeping the memory secure](#8-keeping-the-memory-secure)
- [9. Skills](#9-skills)
- [10. Known limits](#10-known-limits)
- [11. Choices of this design](#11-choices-of-this-design)
- [12. Open points](#12-open-points)
- [13. What the build showed](#13-what-the-build-showed)

## 1. What is decided

Decided on 2026-12-28:

- The agents of one tree share a memory. This memory must be secure.
- At the end of a run an agent hands its important points to the
  instance above. That instance takes them in or drops them. This
  repeats up to the level of the project.
- Agents can use models, MCP servers and skills.
- Embedding models are used where they help.
- A worker reaches the system through NATS alone. The server alone
  writes to PostgreSQL.

Decided on 2026-12-29:

- Skills follow the format of Agent Skills.
- A shell command of an agent runs in a container. Before it runs,
  it passes fixed rules, then a judge, then a person when the
  judge is unsure.

Settled for this design on 2026-12-29, each for now:

- The coordinator decides in most cases what enters the memory of
  a project. A person decides seldom.
- Each agent has a memory of its own, so that no agent writes over
  what another one marked.
- The memory has levels. A project has one, a thread has one, and
  so has each agent of a tree. An agent reads its own and every
  level above it. So work does not begin from nothing each time.
- An agent writes into its own memory alone. At its end what it
  found is handed to the level above. That level takes it in or
  drops it.
- Not every agent reads everything above it. An agent that reaches
  outside of the system, or one that only does a small task, can
  be kept from that.
- The notes that an agent keeps for itself over a long run lie at
  the server, in its own memory. A workplace has no part for them.
- An agent that ended does not work again. So its memory goes to
  its parent as an archive. The parent keeps a short version in
  its own memory: the points that matter, each with a reference to
  the original.

Settled for this design on 2026-12-30, each for now:

- A small part of the memory comes with a task, and it has a limit
  in characters. The pinned entries of the project come in full, up
  to 4,000 characters. The points of the thread come with their
  first line, up to 2,000 characters. A sentence says how many
  entries there are beyond that and which tool finds them. The
  rest an agent looks up. Both limits are settings.
- The types read as far as this table says. Each line is a setting
  in the file of the type.

  | Type | Reads | Marks points of its own |
  |---|---|---|
  | coordinator | the project | decides what enters the project |
  | dispatcher, engineer | every level above | yes |
  | integrator, integration-reviewer | every level above | yes |
  | reviewer, change-reviewer | every level above | yes, as findings |
  | repository-reviewer | every level above | yes |
  | part-reviewer | its parent alone | no, it leaves its findings in files |
  | reader, researcher | its parent alone | yes |
  | web-researcher | nothing but its own | yes |
  | adviser | nothing | no |

  The lines of the `repository-reviewer` and the `part-reviewer` came
  later on the same day, with the review of a repository. They are
  choices of that step.

  Types that came after this slice are not in the table. Those of
  [TENTH_SLICE.md](TENTH_SLICE.md) and
  [FOURTEENTH_SLICE.md](FOURTEENTH_SLICE.md) read every level above.
  These designs chose that.

  The engineer reads every level although its commands have a
  network. Without what the project knows it cannot work. The risk
  is the one that the project took for that network.
- Agents that work side by side do not read each other.
- A search by meaning is not part of this slice. It is a later
  step.
- The coordinator asks a person about a point in two cases. The
  point speaks against an entry of the memory or against the
  instructions of the project. Or it is a decision or a convention
  that binds all later work and came from an agent, not from a
  person. Everything else it decides itself.
- The seven kinds of points stay for the start. After the first
  runs against a real model the kinds that nobody used are
  removed. The list is a setting.
- A search covers the short versions of the levels above an agent.
  It does not cover an archive. An agent gets into an archive by
  following a reference, one entry for each call.
- Nothing is removed from an archive by itself. A project has a
  limit for the size of its archives, and the web interface shows
  how full it is. When the limit is reached the web interface says
  so, and a person starts the clearing. What no entry refers to
  goes first, from threads that are closed.
- A fixed text tells an agent to use the memory. Every type with
  the tools of the memory gets it beside its own text. It says to
  look at what is there before the work begins, to mark what would
  cost the next run time, and that what is marked goes to the
  level above.
- A skill names what it needs beyond the image of the sandbox. An
  agent whose type allows the network adds that in its workplace
  with an ordinary command, which is checked as every command. An
  agent without a network gets the skill only when the image holds
  what it needs. A skill does not open the network of a type.
- The notes of the coordinator are entries of the memory. They are
  private: the coordinator and a person read them. The notes that
  exist are moved there, and nobody has to release them.
- The other agents keep no notes for now.

The ideas on the memory are in [IDEAS.md](IDEAS.md), section 8. One
of them shaped this design and is no fixed rule: a point from below
is data and no instruction.

## 2. Where the system stands

This is the state before the slice was built.

- An agent hands one thing to its parent: the text of its answer.
- A run of a thread gets the record of its thread. Nothing reaches
  another thread of the project.
- A project has instructions that a person writes. Nothing that an
  agent learned gets into them.
- An agent gets the instructions of its type and of its project. It
  cannot load a procedure for one kind of task.
- The framework comes with a package of ready parts. One of them is
  a memory with a store on PostgreSQL. Its documentation says that
  its separation by namespace is no system of rights and that its
  search is plain text. Whether the package holds a part for skills
  was not read for this design.

## 3. What the slice does

1. An agent marks a point as important while it works. A point has a
   kind, a text, a reason and its evidence. It goes into the memory
   of that agent.
2. The memory has levels: the project, the thread and each agent
   of a tree. This is the memory that a tree shares.
3. An agent reads its own memory and every level above it. A parent
   reads the memory of its children while they work.
4. At its end an agent hands its points to its parent with its
   answer. Its whole memory becomes an archive of the parent. The
   parent takes the points that matter into its own memory, each
   with a reference to the original.
5. What the first agent of a run took in goes to the thread. What a
   thread holds is offered to the project. The coordinator decides
   which to take in and asks a person when it is unsure.
6. A finding of a review is a point with an outcome. So it shows
   what became of each finding.
7. A skill is a folder in the format of Agent Skills. An agent gets
   the list of the skills it may use and loads one when its task
   calls for it. A skill can bring programs.

## 4. What it leaves out

- A memory above the projects.
- A search by meaning. The search of this slice is by words.
- A model that checks a point before it is read.
- A skill that widens what an agent may do.
- A skill that is fetched from another machine.
- MCP servers.
- A role of its own that keeps the memory. The coordinator does that
  step.
- A memory that is filled when the context of an agent is shortened.

## 5. Points

- A point is a record, not free text. It has a kind, a text of a few
  sentences, a reason and its evidence: the file, the commit or the
  run that it rests on.
- The kinds in this design are a decision, a fact, a convention, a
  warning, a finding and a note. An open question was a kind too, and
  in 191 runs nobody marked one. What stays open stands in the answer
  of an agent. A setting of the server switches the kind on again.
- A note is what the coordinator writes for its later runs: the
  goals that are open and what it agreed on with the person. It may
  be longer than another point. It is private and is not offered to
  anybody.
- A finding says that something is wrong or missing, with its place.
  It has an outcome: open, settled, or dropped with a reason. The
  one who gets the finding sets the outcome, not the one who made
  it.
- An agent marks a point with a tool. The server stores it with the
  agent, the run and the time.
- A point has at most 600 characters and its reason at most 400. It
  rests on at most five pieces of evidence. A note has at most 8,000
  characters. A project has at most 30 notes with 60,000 characters
  together. An agent has a limit of points for each turn.
- A point has a number that is unique at the server. A model copies
  a number more safely than a long id. The number alone opens
  nothing. An agent that may not read a point gets the same answer as
  for one that does not exist.
- A text that has the form of a password, a token or a key is
  refused.

### The levels of the memory

| Level | Whose it is | Who writes into it | How long it lasts |
|---|---|---|---|
| Project | the project | the step of section 7, and a person | as long as the project |
| Thread | one thread | the end of each of its runs | as long as the thread |
| Agent | one agent of a tree | that agent alone | until the agent ends, then as an archive of its parent |

- An agent reads its own memory and every level above it: that of
  each agent between it and the first agent of its run, that of its
  thread and that of its project.
- An agent writes into its own memory alone. It adds points there,
  and it can change or take back a point of its own. No tool changes
  a point of another level. The notes of the coordinator are the one
  exception.
- A point can name a point of a level above that it corrects. That
  changes nothing at once. When the new point gets to that level,
  it takes the place of the other one, which is out of date from
  then on and stays stored. So a later run can put right what an
  earlier run of its thread got wrong.
- The type of an agent says how far it reads: every level above,
  the memory of its parent alone, or nothing but its own. A type
  that says nothing reads every level above.
- A type can say that its agents keep no memory at all. Such an
  agent reads no level, writes no point and gets no tool of the
  memory. It hands back its answer alone, and it leaves no
  archive. This is meant for an agent that does one plain piece
  of work, such as running a command. Which types that are is
  set in their files and can be changed there.
- A type that reaches outside of the system reads nothing but its
  own, unless its file says otherwise. What such an agent read could
  leave with its next question. That holds for a type with a tool for
  the web and for one whose commands have a network.
- A parent reads the memory of its children with a tool while they
  work. It changes nothing there.
- Agents that work side by side do not read each other. What one
  of them found reaches the others once the parent took it in.
- A point that was changed keeps its earlier wording at the
  server.
- A point of another level is shown with where it came from and is
  marked as information.
- No agent of another run reads the memory of an agent, and no
  agent of another project reads anything.

### Notes

- The coordinator works over many runs, and each one gets a summary
  of the runs before. What it needs for longer it writes as a note.
- A note is written with a tool of its own. As with every tool, the
  file of a type says whether its agents have it. For now that is
  the coordinator alone.
- A note lies at the level of the console. It counts as soon as it
  is written, also when the run fails after that. The coordinator
  reads one, words it anew and takes it back with the tools for
  points.
- A run of the console begins with the list of the notes, each with
  its number and its first line.
- A person reads the notes on the page of the memory, writes one,
  changes one and takes one back. An undo brings the words from
  before.
- The context of an agent that works for long has to be shortened
  at some point. The [ninth slice](NINTH_SLICE.md) proposes how. What
  matters is written down before that. Then other types get the
  tool too, and their notes lie in the memory of the agent. Until
  then an agent has its whole history before it.

## 6. The way up

1. **From a child to its parent.** The answer of a child carries its
   points. The parent sees them beside the answer.
2. **What the parent does with them.** It takes a point in or leaves
   it, with a tool. A point that it took in is an entry of its own
   memory from then on. The parent can word it shorter. The entry
   refers to the original. For a finding it sets the outcome. It
   can do this at once or at its end. An agent that is about to end
   and did not decide on a point of a child is reminded once. A point
   that stays undecided lies in the archive and is not handed up.
   Without the reminder a forgetful parent would keep everything from
   the levels above it. A finding that is settled goes no further up.
   What was wrong is mended, and the finding lies in the archive with
   its outcome. One that is open or was dropped goes up, so that a
   later reviewer does not bring it up again.
3. **From a run to its thread.** What the first agent of a run holds
   at its end goes into the memory of the thread and shows on its
   page. That holds for a run that failed or was stopped as well.
4. **From a thread to the project.** It is offered to the memory of
   the project, as the next section says.

### The archive

- When an agent ends, its memory is closed. Nothing changes it
  from then on. It becomes a part of the archive of its parent,
  as it was, with every point and its earlier wordings.
- The memory of the parent holds the short version: the points it
  took in, each with a reference into the archive. What it did not
  take in is not lost. It lies in the archive.
- An agent that reads the memory of a level above it follows a
  reference with a tool and gets the original.
- When the parent ends, its memory and its archive go to its own
  parent in the same way. The memory and the archive of the first
  agent of a run go to the thread.
- So a chain of references leads from an entry of the project
  down to the point of the agent that found it.
- A clearing goes in two steps, and a person picks how far. The
  first removes what nothing refers to, from threads that are
  closed. The second also removes the originals that only an entry
  out of use or the memory of a closed thread refers to. Such an
  entry then says that its original was removed. The original of an
  entry in use is never removed, and nothing of an open thread is.
  The same holds for the original of an offered entry, and for a
  closed thread in which something still goes on. That is a run that
  did not end, or a result that waits for its way into the project.
- A point of a closed thread that no entry was made from stays in
  both steps. The first agent of a run put it there, so it is no
  leftover of a child.
- A clearing first says what would go. It then removes no more than
  it said. It cannot be undone.
- An archive that is full stops nothing. New points are kept. The
  web interface says that it is full.

The next run of a thread reads the memory of its thread as a level
above it. A part with a limit comes with the record. The rest is
read with a tool.

A second round of a review does not begin from nothing. The new
reviewer reads the memory of the agent that spawned it. That holds
the findings of the first round with their outcome.

## 7. The memory of a project

### What an entry is

- An entry is a point that was taken in. It keeps its kind, its
  text, its reason, its evidence and its origin.
- An entry has a state.

  | State | What it says | Who sets it |
  |---|---|---|
  | offered | nobody decided on it yet | a thread that comes to rest |
  | in use | it was taken in | the coordinator or a person |
  | left out | it does not help later work | the coordinator or a person |
  | out of date | another entry took its place | who took that one in |
  | blocked | no agent is to read it | a person |

- Only an entry in use reaches an agent. The coordinator also gets
  the offered ones, to decide on them.
- A person can pin an entry in use. Pinned entries go with its task
  to every agent of the project whose type reads the level of the
  project, up to a limit of characters.
- What counts toward that limit is the text that an agent gets for
  an entry: its kind, its words, its reason, what it rests on and
  where it came from. The server writes that text and counts it. A
  pin or a change that would pass the limit is refused, and so is a
  limit below what is pinned.
- The server writes that text anew for each task. A later version of
  the server can write more of an entry than the one that counted it.
  So what goes with a task keeps to the limit by itself. A pinned
  entry that does not fit is only counted in the sentence that names
  the tools.
- An entry that is no longer in use loses its pin. One that takes
  the place of a pinned entry gets the pin, when it fits.
- An entry that lost its place names the one that has it. The new one
  names those whose place it took.
- What is blocked or out of date in the project is so in its thread
  as well. The point of the thread that the entry was made from gets
  the same state in the same step. Otherwise the later runs of that
  thread would go on reading it. An undo brings both back. An entry
  that was left out stays in use in its thread.

### How a point gets in

- When a thread comes to rest, its points that were not offered yet
  are offered to the project. A finding that was dropped is not
  offered. It matters in its thread alone.
- The points of a run that brought the result of its thread in, or
  checked it, are offered as well. The coordinator gets no notice
  of such a run. Its points come with the next run of the console.
- When a point loses its place in its thread before anybody decided
  on its offer, that offer is out of date too.
- The coordinator gets them with the notice of that thread. It
  takes each one in or drops it, with a reason. It also marks an
  entry of the memory as out of date when a new point replaces it.
- A notice holds at most 8,000 characters of offered points. The
  coordinator lists the rest with a tool. In a project that sends no
  notices the points come with the next run of its console. No run
  is started for them.
- An agent that did not decide on every point is reminded once, and
  so is the coordinator. What it leaves open even then stays
  offered. Later runs of the console are told how many such points
  there are, and not the points again.
- A run of the console is told of the memory once, when it begins.
  What comes up while it waits goes to the next run. So does what a
  person decided and did not fit. A run that ended before its first
  step was told of nothing.
- A coordinator whose type does not read the level of the project is
  told of no point. The offers stand on the page of the memory then,
  and a person can decide on each. They are not listed among what
  waits for a person. The setting that a person decides on every point
  does that.
- The first decision on a point holds. Whoever comes later is told
  what was decided and by whom. A person can decide on every open
  offer, also on one that nobody asked them about.
- An offer names the entry that it touches. That is the entry that
  the point corrects. Or it is the entry that was made from another
  point of the thread, whose place the new point took there. Such an
  earlier point can correct an entry too, and the offer names that
  one then. When the entry lost its place meanwhile, the offer also
  names the one that has it now. The list of the offers says the
  same.
- When the coordinator is unsure about a point, it asks a person.
  The question shows in the console and in the list of what waits
  for a person.
- Such a question belongs to the point and to no run. The
  coordinator says why it is unsure, names the entry that the point
  speaks against, and goes on. The line of the console does not
  wait, and several questions can be open side by side.
- The person keeps the old entry, takes the new one, or writes the
  entry in words of their own. That holds at once, without a model.
  The coordinator is told at its next run. No run is started for
  it. Of a point that the person blocked it gets the number and no
  words.
- A question shows every entry whose place the new one would take at
  that moment. That is the entry that the point corrects and the one
  that the coordinator named, or what stands in their place by now.
  Taking the new one replaces exactly these, unless the person says
  that both hold.
- A question stays open when the old entry changes its state
  meanwhile. When nothing stands in its place, the question shows the
  old one with its state, and nothing is replaced.
- When a point speaks against the instructions, the question shows
  both. A person changes the instructions by hand. The point is
  left out then, since the instructions hold it.
- A project can say that a person decides on every point. The
  fifth slice proposes modes for that, and this matter is one of
  them. The points of one thread are then one question. What the
  coordinator asked before stays a question of its own. When a
  person changes that setting, the offers that are open go to the
  one who decides from then on.
- Every decision shows in the web interface with its reason. A
  person can undo the newest one. State, words, kind, reason and
  pin are then as before, also those of an entry that lost its
  place. An entry comes back without its pin when that does not fit
  any more, since others can have been pinned meanwhile. An entry
  that is offered after that waits for a person.
  The coordinator is not asked again. An undo does not change the
  instructions back.
- An undo is refused when one of the entries that the decision changed
  was changed once more since. The answer names that entry, and the
  person takes the later change back first. An undo cannot be undone.
  The person decides again instead.
- A person can also write an entry by hand, change one and block
  one. An entry that was written by hand is left out when that is
  undone. Nothing is deleted.
- The coordinator can mark a point itself. That is meant for what a
  person said in the console and what every later thread has to know.
  Such a point does not stay in the console. It goes into the project
  at the end of the run, since the coordinator decides there anyway.
  After a run that failed or was stopped it is offered instead. So
  nothing gets to every agent that nobody looked at. It is offered too
  where a person decides on every point, and when another entry took
  the place of the one that it corrects during the run. When the
  coordinator itself decides something that binds all later work, it
  asks a person first, as it does for the decision of another agent.
- The run that sums up the talk of a console marks points too, before
  it writes the new summary. It looks first at what the project has.
  Its points are only offered, since it can ask nobody. The next run
  of the console decides on them.
- The notes of the coordinator lie in the memory too and are no
  entries for all. They hold what it plans and what it agreed on
  with the person. What the agents of every later thread have to
  know goes into the project as every other point.
- A person can use an entry again that is out of date. The one that
  took its place is then out of date itself, and the pin goes back.
  The same holds for what its thread put in its place. That can be
  an entry, or an offer on which nobody decided yet. The person can
  also say that both hold.
- In the same way a person takes in a single point that was left out.
  An undo would bring back everything that the same decision left
  out.
- Before a person takes a point in or uses one again, the page says
  which entries lose their place by it, or that none does. The server
  works that out, as it does for a question.
- A point that says word for word the same as a blocked entry is
  blocked as well. The server compares them. Spaces, line breaks and
  capital letters make no difference. So the coordinator does not
  read what a person blocked. A person can undo that for a single
  point.

### How an agent reads it

- An agent whose type reads the level of the project gets the
  pinned entries with its task. It asks for nothing to get them.
- The sentence that comes with a task, as section 1 says, counts the
  points of the agents above too. So a reviewer of a second round
  learns that findings of the first one are there.
- What comes from the memory stands behind the instructions of the
  type and of the project, and before the record of earlier runs. It
  changes less often than that record. So more of a request stays the
  same from run to run, which the cache of a provider rewards.
- A point of the thread does not come twice when the entry that was
  made from it is pinned.
- The timeline of a run keeps what came from the memory with the
  task of an agent, as the model got it. So a person can see later
  what the agent knew when it began. An event holds at most 16,000
  characters of a text. A project with larger limits keeps the
  beginning there.
- A tool searches the levels above an agent by words and returns
  what fits, with the level it came from. Another tool lists the
  points of one level by kind. Of the project they return the
  entries in use.
- A type names these tools, as every tool. The types of the example
  get them.
- An entry is shown with its kind and its origin and is marked as
  information.
- An entry can speak of work that an agent does not find in its copy
  of the repository. So it says when the result of its thread is not
  brought in yet, or was given up. The server looks that up each time
  an entry is read.
- Whoever gives up the result of a thread learns which entries in
  use came from it. The coordinator gets them with the answer of its
  tool, each cut to a size, and a person sees them on the page.
  Nothing changes by itself, since what was found can hold all the
  same.

### Memory and instructions

- The memory holds what was found. The instructions of a project
  hold what a person demands. An entry does not turn into an
  instruction by itself. A person can copy one there.

## 8. Keeping the memory secure

- A working agent does not write into the memory of a project. An
  entry gets there through the step of section 7 alone.
- An agent writes into no level but its own. A child that was led
  astray reaches the level above only through the step in which
  its parent takes a point in or drops it. The coordinator writes
  its notes at the level of its console, which no other agent reads.
- The server decides by the place of an agent in its tree and by
  its type what it may read. No agent names a level that it is not
  below.
- An agent that reaches outside reads no level above it, so that
  nothing from there leaves the system through it.
- A point is a record with a kind and a limit. Long free text, which
  can hide an instruction, has no place in it.
- A point and an entry are marked as information wherever an agent
  reads them.
- Every entry shows where it came from. A person can block it. A
  blocked entry reaches no agent.
- A worker reaches points and entries through the server.
- The search returns a limited number of entries with a limit of
  characters.

## 9. Skills

### What a skill is

The specification of Agent Skills was read on 2026-12-29 and again
on 2026-12-30. Its address is in [IDEAS.md](IDEAS.md), section 17.

- A skill is a folder. It holds a file `SKILL.md` with a head and
  the instructions as text. The head names the skill and describes
  what it does and when to use it.
- The name has at most 64 characters: small letters, digits and
  hyphens. A hyphen stands neither at its beginning nor at its end, and
  no two follow each other. It is the name of the folder. The
  description has at most 1024 characters.
- A skill can hold more: a folder `scripts` with programs, a folder
  `references` with texts and a folder `assets` with templates and
  data.
- The skills of Officina lie in a folder of the folder `config`. A
  skill that was written for another agent system can be put
  there as it is.
- A person puts a skill there. Its text counts as instructions, as
  the text of a type does.
- The server reads the skills and refuses one whose head breaks the
  format. A field that the specification does not name is left
  alone, since skills for other systems have some.
- A skill that is refused does not stop the server. The log and the
  web interface name it with the reason. The same holds for a name
  in a type or a project for which there is no skill. A project can
  name one that comes later.
- The instructions in `SKILL.md` have at most 50,000 characters, and
  the whole file at most 60,000. A skill has at most 200 files and
  10 MB. One that holds a link is refused, since the link could lead
  out of its folder.
- Folders with the name `.git` or `__pycache__` are no part of a
  skill. The first comes along when a person clones one, the second
  when its programs run.

### Who may use which

- A type names the skills its agents may use, or says that it may
  use all. The field is called `skills`. A type without it has none.
- A project says the same. It begins with all. An agent may use what
  both allow. So a project narrows what a type may do and does not
  widen it.
- Without a project the type alone decides.
- A skill that an agent may not use gets the same answer as one that
  does not exist.
- The setting of a project counts at once, also for an agent under
  way. A changed skill counts after the next start of the server.

### How an agent loads one

The format names three stages, and this design follows them.

- An agent gets the list of its skills with its task: the name and
  the description of each. It does not get their text. The list has
  at most 8,000 characters. A skill that does not fit any more
  stands there with its name alone.
- The tool `load_skill` returns the instructions. The tool
  `read_skill_file` reads a file of the skill. An agent that may use
  at least one skill has both. Its type does not name them.
- The task says what has to come out, and the skill says how to get
  there. The agent is told so beside the list and at the head of the
  skill that it loaded. The types that write tasks for others are told
  to leave the way out. In a run against a real model two agents had
  loaded a skill and passed its program by, since their task described
  another way.
- A skill that was loaded stays in the stored steps of the agent, so
  a later turn has it without loading it again.
- The web interface shows in the timeline which skill an agent
  loaded.

### The programs of a skill

- A program of a skill runs as a command of the agent, in the
  container of its workplace. So it passes the check before a
  command. It has a network only when the type of its agent allows
  one.
- When an agent with a workplace loads a skill, the files of the
  skill are copied into the part `skills` of the workplace, into a
  folder with the name of the skill. The worker gets them from the
  server. A container still sees one folder from outside.
- The files in `scripts` can be run as programs there. An agent can
  change its copy. That stays in its workplace. Loading the skill
  again copies it anew.
- An agent without the tool for commands reads a program of a
  skill and cannot run it.
- The head of a skill can name tools that are allowed in advance.
  The specification marks that field as experimental. This design
  does not act on it. A skill does not widen what an agent may do.
- The first skill makes a Word document out of a text in Markdown.
  It has a program of its own and needs a library that the image
  holds.

### What a skill needs

- The head of a skill says what it needs, in a form that code can
  check. The specification has the field `metadata` for what a
  system adds, a list of keys with a text each. Two keys belong to
  Officina.

| Key | What it holds |
|---|---|
| `officina-programs` | the names of programs, with a space between two |
| `officina-python-packages` | the names of Python packages, in the same way |

- A name stands there without a version. A skill that needs a
  certain version says so in its instructions.
- The field `compatibility` is free text. The agent reads it with the
  instructions, and no code acts on it. A skill that has it and none
  of the two keys is loaded without a check.
- The worker looks whether the image of the sandbox holds what is
  named. It asks in a container of that image without a network,
  with fixed code that gets the names as arguments. It asks once for
  each name and image.
- An agent whose type allows the network is told what is missing.
  It adds that with an ordinary command. It goes into the workplace,
  since the files of the container cannot be written. So a package
  of a language can be added and a package of the system cannot.
  Nothing is kept between two containers, so every run adds it anew.
- For an agent without a network a skill that misses something is
  not loaded, and the agent is told what is missing.
- An agent without the tool for commands gets the instructions in
  any case. No container is asked for it.
- The server does not know what the image holds. The worker reports
  with each load how it went and what was missing. The timeline of the
  run shows it. The list of the skills shows what each needs and how
  its newest load went.

## 10. Known limits

- A point is marked as information. A model can follow it all the
  same. The record with a kind and a limit makes that harder and
  does not prevent it.
- A parent reads the memory of a child before anyone looked at it.
  A child that was led astray can so reach its parent.
- Agents side by side learn nothing from each other while they
  work.
- A parent is a model. It can drop a finding that was right, or
  leave a point that mattered. Both stay in the archive. Nobody
  looks there unless something leads to it.
- An archive grows with every agent below. Nothing clears it by
  itself. A person does that when the limit of the project is
  reached.
- The console of a project is never closed. So a clearing removes
  nothing of its runs, and that part of the archive only grows.
- A large memory costs time at the server. This was measured on
  2026-12-30 on a machine for development, with 5,000 entries of a
  project, 5,000 points of a thread and 5,000 of an agent, each of
  about 400 bytes. The numbers are the median of five.

  | What | Milliseconds |
  |---|---|
  | the start of a turn of an agent | 236 |
  | the search of an agent | 194 |
  | a page of 20 entries of the project | 172 |
  | a page of 100 points of the thread | 12 |
  | the size of the archives and what a clearing removes | 67 |

  How this grows beyond that was not measured.
- The check for the form of a secret works by patterns. It misses a
  secret that has another form.
- A refused text stays out of the memory and not out of the history.
  The call of the agent is an event of its run, as every call is.
- A blocked entry can come back in other words. Then it is offered
  anew.
- The search is by words. It misses an entry that says the same in
  other words.
- The coordinator decides on most points, and it is a model. A
  point that was led astray and convinces it reaches every agent of
  the project. A person sees each entry with its origin and can
  block it.
- A skill from elsewhere brings instructions and programs that
  nobody of this project wrote. The check before a command and the
  container hold for its programs. Nothing checks its text.
- What a skill needs is loaded from the network in every run of
  an agent that has one. That costs time, and it runs programs
  that nobody of this project wrote. What is needed often belongs
  in the image.
- A parent decides what it takes in. What it leaves is seen by the
  level above only through the archive.
- The memory of a thread can hold the same point twice, when two of
  its runs marked it. The server does not compare them.
- A skill can do what the tools of its agent can do, and no more.

## 11. Choices of this design

This design made these choices on its own. Each can be made
differently.

1. A point is marked with a tool while an agent works, not written
   into its answer.
2. The memory of a tree has a level for each agent. An agent reads
   upwards and not sideways.
3. A parent takes a point in or leaves it. What it took in is a
   short entry with a reference. Everything else stays in the
   archive.
4. An agent can change and take back a point of its own. The
   earlier wording stays stored.
5. Pinned entries go to every agent whose type reads the level of
   the project. All others are found with a tool.
6. The search is by words.
7. An entry does not turn into an instruction by itself.
8. The files of a skill are copied into the workplace, and a
   program of a skill runs as a command.
9. An agent may use the skills that its type and its project both
   allow.
10. There are seven kinds of points. A finding is one of them and
    has an outcome. A note is one that is not handed up.
11. The field of a skill that allows tools in advance is not acted
    on.
12. A parent reads the memory of its children while they work.
13. The memory of an agent that ended is kept whole, as an archive
    of its parent.
14. A type says how far its agents read. One with a tool for the web
    or with a network for its commands reads nothing above it unless
    its file says otherwise. A type can also say that its agents keep no memory
    at all.
15. A point that corrects one of a level above takes its place only
    when it gets to that level.
16. A person alone pins an entry. A new entry gets the pin of the
    one whose place it takes.
17. A question about a point holds up no run, and the verdict of a
    person holds without a model.
18. An undo gives the matter to the person. The coordinator is not
    asked again.
19. A full archive stops nothing. Its limit is 10 MB unless a
    project sets another.
20. A clearing never removes the original of an entry in use.
21. An entry that is used again takes its place back, unless the
    person says that both hold.
22. The numbers in section 5, and that a point is named by a number.
23. An agent is reminded once of the points that it did not decide
    on.
24. The fixed text on the memory is a file in the folder `config`, as
    the texts of the types are.
25. A block and the loss of its place reach from an entry down to the
    point of its thread.
26. What a skill needs stands in two keys of its head, as names
    without a version.
27. A skill that is refused does not stop the server.
28. A project begins with all skills that its types may use.
29. The limits of a skill and of the list of skills, and what the
    first skill does.
30. A settled finding is not handed up, and a dropped one stays in
    its thread.
31. What the coordinator marks itself goes into the project at the
    end of its run.
32. An entry says when the result of its thread is not part of the
    project.
33. A point that stays undecided is not told again and again.
34. A run that sums up a talk offers points and puts none to use.
35. A run of the console is told of the memory when it begins, and
    not while it goes on.
36. An undo brings a pin back only when it fits.
37. A note has a tool of its own, lies at the level of the console
    and counts as soon as it is written.

## 12. Open points

What was open before the build is settled in section 1, each for now.
The first runs brought up one point.

1. Whether the entries of a project come with a task by their first
   line, as the points of a thread do. An agent learns only how many
   there are. [Section 13](#13-what-the-build-showed) says how many
   agents looked them up. Settled by the directory of the memory,
   built on 2026-12-31: each entry has a line, and an agent gets these
   lines with its task. See
   [MEMORY_DIRECTORY.md](MEMORY_DIRECTORY.md).

## 13. What the build showed

The slice was built on 2026-12-30. Where this section and a section
before it differ, this section says what is built.

### What was settled while building

1. All notes of the coordinator stand in the list that a run of the
   console begins with. A search does not cover them.
2. An undo that brings a note back needs room for it. Without room the
   server refuses it and says so.
3. The first agent of a run can say what became of a finding that an
   earlier run of its thread got. Before that a finding stayed open
   after it was mended.
4. A summary may be a quarter longer than the number that the
   coordinator is told. A model cannot count characters, and each
   refusal costs one more request with the whole answer.
5. The tools for files take a path such as `../temp/notes.txt`, as an
   agent knows it from its commands. What a program loads into a cache
   lies in a folder of the workplace, since the place for temporary
   files in a container is small.

### What was tried

- Tests with models that stand in for a real one play the whole way
  through. A point goes from an agent to its thread and to the project,
  and the coordinator decides on it. A person changes an entry, blocks
  it and undoes a decision. An archive is cleared.
- One thread was run with the cheapest Claude model. It took 109
  seconds and cost 0.018 dollars. An engineer marked one point, a
  decision with its reason, and the agent above took it in.
- A project of its own was worked on over more than twenty runs of its
  console, before the run below. Points 3 to 5 above come from there.

### The whole against real models

The run was made on 2026-12-30 with the small repository for trials,
which holds the fees of a car park. The coordinator used Claude Opus
5.6. All other agents and the judge used the cheapest Claude model. The
console had 38 runs, and its eight threads had ten.

1. A goal left a rounding open. The coordinator settled it by itself
   and marked it with its reason.
2. The person named a rule for all later work. It was in the memory at
   the end of that run. The next goal was done by it. The coordinator
   had named it in the task, so this does not show whether the agents
   had found it by themselves.
3. A data sheet in the project spoke against an entry. The engineer
   stopped, and its thread asked. The coordinator knew the entry and
   asked the person, with two ways worked out. The new entry took the
   place of the old one and names the exception.
4. A page for customers was made as a Word file with the skill. The
   coordinator read its text and sent the first version back, since its
   examples were wrong. The second one is right.
5. The coordinator kept a note over all runs and changed it as the work
   went on. A thread that asked for it by its number did not get it.
6. A goal needed a command that a fixed rule refuses. The coordinator
   did not ask for a yes that would change nothing. It named what the
   person can do and put the rule into the memory.
7. The coordinator added a link whose address the person gave. For a
   second link it proposed an address and asked.
8. It wrote a plan as a file of the project and changed it later,
   without a thread. The change of a file from the repository went to a
   thread. Both copies were the same afterwards.

18 points were marked, 7 by the coordinator and 11 by other agents.
Threads offered 8 of them to the project. The coordinator took 3 in and
left 5 out, each with a reason.

The run cost 3.82 dollars, of which the coordinator took 3.67. The
trial system had smaller limits for the summaries than the default. So
12 of the 38 runs of the console only shortened the talk. They cost
about 1.09 dollars.

It showed these weak places:

- An agent learns with its task how many entries the project has, and
  not what they are about. In this run and in the project before it 17
  engineers were told so, and 7 of them looked. Of 19 dispatchers 5
  did, and of 10 reviewers of a change 9. Nobody had pinned an entry.
- A researcher reads the level above it alone. The agent that spawned
  one did not know that. So the first try at the page for customers
  was made without the entries of the project.
- A link that was stored without one of its fields stopped the
  console. That is mended.

Not seen with a real model were a question about a point that a person
answers with a verdict, and a point that names the entry it corrects.
Nobody marked a point of the kind `question`. It is not in use by
default since then.
