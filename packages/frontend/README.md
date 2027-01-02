# benethos-officina-frontend

The web interface of the Officina server, in TypeScript with React. It
shows results, messages and the history of the agents in real time.

Officina is a system of AI agents that work together on IT projects and other
digital projects. The [README of the repository](../../README.md) describes it.

The interface is built with Vite, a build tool for web pages. Node 26 is
required, or at least 24.15 or 22.22.2 of the older lines.

```
npm ci
npm run dev
```

The second command serves the interface for development. It passes requests
under `/api` on to the server, which it expects on port 8400 of the same
machine.

`npm run build` writes the built pages into the folder `dist`. The server can hand them
out at its own address, as its README
[describes](../server/README.md#the-pages-of-the-web-interface). Its image does so. It
sends a policy along, and the server for development does not. Under that policy a browser
runs no script and no style that stands in `index.html` itself, and it loads nothing from
another address. So try a change that touches one of these with the built pages too.

The build takes the comments with the licences out of the scripts. So it also writes
`dist/.vite/license.md`, with the name, the version and the licence of each package in them.
Vite does not look into the script that runs as a worker of the browser.
`src/licences.test.ts` holds that the file names the packages of that script too.

`src/api/schema.ts` holds the types of the API. It is generated from the
description of the API in `packages/server/openapi.json`. After a change of
that file `npm run types` writes it anew.

| Folder in `src` | What it holds |
|---|---|
| `api` | the types of the API, and what sends a request |
| `blocks` | the building blocks that the pages are made of: buttons, cards, rows, fields, the bar and the head of a page |
| `live` | what the pages show, kept up to date over WebSockets |
| `views` | the pages and their parts |

`views` uses `blocks`, `live` and `api`, and `live` uses `api`. `blocks` uses none
of the three, and `src/folders.test.ts` holds that. A block has a CSS file of its
own beside it. `style.css` holds the colours, the sizes and the frame. Every part that
scrolls has a `position`, and `src/scrolling.test.ts` holds that. Without it a hidden
text far down in the part would make the whole page longer than the window.
Every request to the server goes through `src/api/ask.ts`, and a test beside it holds that.
It notices when the server asks for a sign-in.
`main.tsx` starts the interface, `views/Entrance.tsx` lets a person in, and `App.tsx` picks
the page.

A list that cannot be loaded says so and asks to load the page again. A page meets that
when it stayed open over an update of the server and asks for a list whose request is gone.
`blocks/Loading.tsx` holds this sentence, and it stands where each list says that it loads.

## The sign-in

Nobody sees a page before they signed in. The address stays, so the page opens that the
person asked for. Whoever signs in with a one-time password sets one of their own first.
While no user exists, the page shows the command that makes the first one. After too many
wrong tries it counts down to the next one.

When a session ends, a cover hides the whole page and asks for the password. The page below
stays as it is, with every text that was not sent. The same user goes on where they were.
For another user the page begins anew. The tabs of a browser share one session. So the page
looks who is signed in when a person comes back to its tab. `live/session.ts` keeps who is signed in. While a
person has to sign in, the live connections rest and nothing is loaded.

A one-time password for another user and the token for a program are shown once, when they are
made. The page keeps each only while it stands there. What lasts longer than a session asks
for the own password again: `views/ProofForm.tsx` is the form for that. A user who is no
administrator does not see the pages of the users, and the page asks the server for
nothing there.
Such a user reads the settings for all projects and gets no button to change them.
A user with a second factor shows it in a second step of the sign-in, and in each such form.
`views/secondWays.ts` keeps which way a person takes: a passkey, a code from an app or a
recovery code. A browser takes no passkey under an address in numbers. The page says so and
names the address that works.

The page learns of the end from the status 401 of a request, or from the code with which the
server closes a live connection. A picture and a download are plain addresses that go past
`src/api/ask.ts`. Between the end of a session and the cover a picture can therefore be
missing, and a download can fail. The live connection brings the cover soon after.

A page names the user who did something: who opened a thread, wrote a task or a message,
answered, decided on a command, stopped a run, took the result of a thread, saved or
removed a file, or changed the memory. `views/persons.ts` holds the one form for all of these places. The own user is
"you", and a user who was removed is "a removed user". Where the server knows nobody, the
page says "a person". A text of another user stands on the other side of a talk.

A project is private until its owner shares it. The owner does that on the settings page,
in the card of `views/SharingCard.tsx`, for reading or for writing. Who writes sets the
agents of the project to work, and changes nothing of the project itself. A tile of the
overview says at an own project whether it is private or shared, and at another one whose it
is. A chat can go into each project in which its owner lets agents work, and the choice says
whose each other project is. When an access ends, the server closes the live connections of
that user. The page joins again and then knows no such project.

`views/access.tsx` decides whether a page shows an act. A page view wraps its content in
`AccessTo`, and a module with an act asks there. A user who only reads sees who owns the
project or the chat where a text field would stand. The server names the access with each
project and each chat. `views/readerPages.test.tsx` lists what each page offers to an
owner, a writer and a reader.

The owner of a chat shares it from its page with `views/SharingCard.tsx`, for reading or
for writing. The head of the chat and of its runs tells every other user whose chat it is.
The page of the chats shows a person their own ones or those shared with them. The overview,
the bar and the form that moves a chat stay with their own. The page of a user says before
somebody switches them off or removes them that their shared chats go out of sight.

`src/api/session.ts` holds the requests of the sign-in. Every page stands below the entrance,
and `useUser` in `live/session.ts` gives it the user who is signed in. A test that shows a
page without the entrance gets a user from `src/setupTests.ts`, unless it names one.

The tests write numbers and times as American English does, whatever the language of the
machine. `src/setupTests.ts` sets this for `toLocaleString` and its two relatives of a date.
A page that used `Intl` directly would not be covered, and its tests would depend on the
machine.

A page that only follows what happens does not keep its session alive. When no person did
something at the page for ten seconds, a request that reads carries the header
`Officina-Follows: 1`. `src/api/person.ts` watches for a click, a key, the wheel and a new
address.

## The pages

A bar at the side leads to every page. Its first part is for all projects, its
second for the project that is picked, its third for the chats with the newest texts.
A page of a thread or a run is marked there at the threads of its project, and one of
the coordinator at the console. The bar is narrow in a small window, and a person can
change its width.

The pages of a project are tabs at its head. The tab Context stands for what its agents are
given: the instructions, the memory, the attachments and the skills. These pages stand in a
second row of tabs right below the first, and the bar shows Context alone. The attachments
have a third row, since files and links have a page each. A number behind the word
of a page says how much there is. A number in the colour for what waits says that a person
has to decide on something in the memory. It stands at Context too, so that nobody misses it
on another page. Context leads to the memory then, and to the instructions else.

| Page | Address | What it is for |
|---|---|---|
| overview | `#/overview` | what waits for a person, the projects with their state, and the newest chats. The first page. |
| a new project | `#/overview/new` | the overview with the form for a project |
| waiting for you | `#/waiting` | decide on commands and on points for the memory, answer the questions of all runs, let a line go on that is held while something waits in it, let agents go on that are paused until a person acts, take a result that the coordinator checked or close its thread without it, and ask once more for a result that did not arrive or leave it on its branch |
| working now | `#/working` | the runs of all projects that work now or begin next |
| the console of a project | `#/projects/<id>` | talk to the coordinator, see what it did and decide on what waits in the project. The first page of a project. |
| the threads of a project | `#/projects/<id>/threads` | list its threads and open one |
| the instructions of a project | `#/projects/<id>/instructions` | read and change what every agent of the project is told |
| the memory of a project | `#/projects/<id>/memory` | what the project has learned: find an entry, read why it is there and how it got there, write, change, pin or block one, and see what is offered, left out, out of date or blocked. A part that folds says how much of it goes along with a task and how much is kept. The notes of the coordinator stand below that. `#/projects/<id>/memory/<number>` shows the entry or the note of that number alone. `#/projects/<id>/memory/<id of a thread>` shows what came from that thread. `#/projects/<id>/memory/notes` leads to the notes. |
| the files that a person gave a project | `#/projects/<id>/attachments` | find a file, load it, see its versions, add one, give it a new version, remove it and bring it back. The tab Attachments leads here. |
| the links of a project | `#/projects/<id>/attachments/links` | the sources from outside that its agents may read: find one, add one, change it and remove it |
| the skills of a project | `#/projects/<id>/skills` | see what skills there are, how each one stands, and choose those that the agents of the project may load |
| the results of a project | `#/projects/<id>/results` | find a file that its agents saved, load it, see its versions, give it a new one, remove it and bring it back |
| the repository of a project | `#/projects/<id>/results/repository` | the files of the state that was packed last, as a tree: open a folder, look at a file and load it, choose another state and have it packed, and load all of it |
| the settings of a project | `#/projects/<id>/settings` | its description, its owner with a way to hand it over, who else has access, its coordinator, its repository, the place of its files, its download and its archive |
| a thread | `#/threads/<id>` | its runs in their order with the files that each one saved, the points that they left, the next task, a message to the agent at work. `#/threads/<id>/<number>` opens the point of that number. |
| the chats | `#/chats` | the talks of a person with one agent, without a project, their own or shared with them: find one and open it |
| a chat | `#/chats/<id>` | its texts and answers in their order, the next text, a new title, sharing, and the way into a project. `#/chats/new` is a chat without a text yet. |
| the settings for all projects | `#/settings` | the writing rules and the language of the answers for every project and every chat, the values that a new project begins with, the workers, the state of the server and what it read from its files |
| a run | `#/runs/<id>` | its agents, their work that nobody merged, its events and the agent that is picked, with its points. `#/runs/<id>/<number>` opens the point of that number. |
| your profile | `#/profile` | the own name, the text for the own agents, the password, the second factor, the sessions, the tokens for programs, and what happened to the own account |
| the users | `#/users` | for an administrator: see who there is and make a user |
| one user | `#/users/<id>` | for an administrator: the name, the role, the ways in and the end of a user, who gets the projects of one who is removed, and what happened to the account |
| the record of the sign-ins | `#/sign-ins` | for an administrator: what happened to the accounts, the newest first |

Each page has an address behind the `#`. The module `views/address.ts` holds
them all. A reload and a link lead to the same page, and
the server knows none of these addresses. The older addresses `#/projects` and
`#/consoles/<id of the project>` lead to the overview and to the console. The address
`#/projects/<id>/context` leads to the first page of Context, which is the one of the
instructions. The address `#/projects/<id>/settings/memory` leads to the memory, since that
had a card in the settings once, and `#/projects/<id>/files` leads to the files of a person.

The form for a new project, and the form that takes a chat into a new one, ask where the
repository comes from: none, an empty one, or one from a Git server. For the last one they
take the address and a credential, and the form for a project the branch too. The
credential goes to the server in a second request. When that fails, the page says that
the project is there and leads to its settings.

The card of the repository takes the credential for the remote of a project. A person
can set it, replace it and remove it. No request returns it, so the page only says
whether there is one.

The card of the download hands the project out as one archive, with every version of its
files, its settings, its memory and the histories of its threads and of its console. The
repository comes along after a person had it packed. A worker does that, so the card
says how far it is. It names the branch and the commit that the pack holds, what was left out
and until when it is there. It is the pack that the tab of the repository shows. So it can
hold a tag or a commit that a person chose there, and the card says so. Its own button packs
the state at which a new thread starts.
A pack does not follow its branch. So the card says in words that it holds the branch as it
was when a worker packed it, with that time. The tab of the repository says the same.
For a project with a remote that is the state that was fetched last. The download works all
the time and comes without the repository until the pack is ready.

The card of the archive puts a project away. An archived project takes no task, and nobody
can take the result of a thread there. It is left out of the lists, unless the filter of the
overview asks for the archive.
The same card takes it back, under a new name when another project has its name by
then.

The page of the skills lists the skills of the server. A project lets its agents use all
of them or only those that a person ticks. Each skill names what it needs, the types of
agents that can load it and how its newest load went. A name in the project for which
there is no skill stays in sight, so that a person can take it out. What is wrong with the
skills at the server stands below them in every project. The number at the tab counts the
skills that an agent of the project can load.

The timeline of a run names the skill that an agent loaded, and the file of a skill that
it read. The event that says how a load went belongs to the entry of its call. The entry
names what the image of the sandbox lacked. A load that was refused says so in its
title. `views/skillCalls.tsx` holds these words.

An agent can end without the work of an agent below it. The page of the run then lists
that work below the agents: whose it is, how that agent ended, the branch and the commit.
It takes this from the events, and only from those whose branch lies in the repository.
While a branch lies in the copy of an agent above, that one can still merge it. The
timeline says for each branch where it lies.

When the server refuses a field, the form names the field and gives the reason of the
server. The page can be newer than the server. When the server does not know a request, the
form says that.

## The result of a thread

Closing a thread asks whether its result is taken or not. Neither choice is the
one that the Enter key picks. Where a project moves nothing, the question says so. It says
it too when the thread changed nothing in the repository, and it names no branch then.

What the project took into its memory from a thread stays in use when the thread is closed
without its result. The question says how many entries that are, and the closed thread says
it too. A link leads to them, since some can speak of work that is no part of the project
then.

In a project where a person confirms each result, the coordinator checks it first. It waits
for the person then, under "Waiting for you", in the console and on the page of its thread.
The entry leads to the run in which the coordinator checked it, and it has the two buttons
that close the thread. The thread still takes a further task, and that takes the entry away.

A thread says what became of its result, at its head and beside its runs: whether the
start of the project holds the work, whether a worker or an agent still brings it in,
or why it stayed on its branch. `views/result.ts` holds the words for each state and for
each reason of the server. What an agent said stands below them as a quotation. A thread
whose result stayed out is open again and says so. One that was closed before the server
kept results says that nothing is known.

A button brings in what the start lacks, for the first time or once more. It stands only
where the server takes the request. No page asks a person to confirm what agents brought
together.

A closed thread has the button "Open it again" where the field for the next task was. Its
hint says what becomes of the work so far. While the result is on its way, the page says that
the thread can be opened again after that. `views/takenBefore.ts` holds what follows from a
result that was taken before. The page says up to which run it counts, who took it and where
the work is, with its request to merge. Later runs are counted apart, in the list of the
threads too, and the question on closing speaks of them alone.

The server enters runs of its own into a thread to bring its result in. The history
names them and folds their task, which is written for the agent. What they leave is not
shown as work of the thread. Of every other long task the first lines stand there, and a
line below them opens the whole of it. The same holds for a long message in the console.

The console lists the threads whose work the server did not bring into the start of the
project, so that nobody takes that work for lost or for brought in. It shows five of them
and a way to all. The list of threads has a pick for them and says the result in each
row. A tile of the overview says how many there are. A person can have brought such work
in by hand, and the server does not see that. So these places say what the server did and
nothing about new threads.

The card of the repository says what a result that is taken does. In a repository without
a remote it moves the start of new threads. A repository that began empty gets no remote,
so the form has no field for one. A remote can be changed and not taken away.

A project with a remote can name what runs there. The card of the repository offers
Forgejo, Gitea, GitLab and GitHub, and it says what naming it does. A result that is taken
then goes there with a request to merge. The card with the result of the thread leads to
that request, or says why there is none, with a button to try again. A result that nobody
took has no such button, since it would leave the system. A request that was there before
is linked and named as such. At GitHub the branch is pushed alone. Nobody looks what
became of a request, so no page says that one is open. Nobody can write to the agent of
such a run, and its page says so in the place of the field. `views/gitServer.ts` holds the
names, and `views/result.ts` the words.

## The points of a run

The agents of a run share a memory. `docs/SEVENTH_SLICE.md` describes it. Below the
card of the agent that is picked, the page of a run shows its points: those that it
marked, those that it took in from the agents below it, the findings that it got and
made, and its notes. A sort of which there is none is left out, with its heading.

The mark at a point says what the agent above did with it. A finding shows its outcome.
An agent sets that at the point that it made when it took the finding in, so the page
reads the outcome there.

A point opens in its row. A closed row shows three lines of a long text. The open one shows
all of it, why the point matters and what it rests on. Below that stands every step with
its time, from the agent that marked it to the newest one.
`views/ofPoints.ts` puts the steps together from all points that were made from one
another. The name of an agent in a step leads to the point of that agent. So there is a
way from a point that was taken in to its original, and back. A point of the first agent
leads to the one that the thread got from it. The row that a link leads to is open, has the
focus and stands in sight as a whole.

The start of an agent holds its task, a long one with its first lines. What the agent was
told with the task stands folded below it, as the model got it: which attachments the
project has, what came from the memory, and the record of earlier runs.

The timeline says in words what an agent did with the memory, and the filter "Points"
shows these entries alone. A call that was refused is shown as the call of any other tool.
What a search or a list found is a text that the server wrote for the agent.
`views/FoundPoints.tsx` reads the points in it, and shows a line of another form as it is.

In a run of the console the agents decide on the memory of the project. The page asks for
the thread of the run to know that. It then says that the points go to the project, and
the timeline says what the coordinator took in, left out, marked as out of date or left to
a person. Those points are not of the run, so the page loads each one by its number.

A turn of the console counts them in one line below the answer. It opens to the points,
each with the reason and the way to its entry. `views/pointActs.ts` reads them from the
calls of the run. The points are loaded when a person opens the line.

What the coordinator marks itself goes into the memory when its run finishes. In a run that
sums up the talk, and in one that failed or was stopped, it is only offered. The line says
which of the two it is.

The server tells no change of a point. The page loads the points again when an event of
the run says that a tool changed one or that an agent ended.

## The points of a thread

At its end a run leaves the points of its first agent to its thread. The page of the
thread shows them beside the runs, the newest first. What the checks found stands by
itself. A point whose place another one took stays in the list and says so.

The five newest of each of the two lists stand there at first. A button shows the older
ones, and it says how many findings among them are open. A point that stands there stays
when new ones come on top.

Each point names the agent and the run that it came from. The run leads to the point
there, where every step stands. The page loads the points again when a run of the thread
changes.

A point also says what the project did with it: taken into its memory, left out, or not
decided yet. `views/DoneByProject.tsx` names who decided it and leads to the entry. What the
thread itself says of a point comes first, for example that a later run put it right.

## The memory of a project

When a thread comes to rest, it offers its points to the project. The coordinator takes a
point into the memory or leaves it out. The page of the memory shows the entries in use at
first. Filters lead to those that are offered, left out, out of date or blocked. The server
filters them and says how many each filter would show.

An entry can have a line that says when a later agent needs it. The line stands directly
below the words, and the forms have a field for it. An agent gets these lines with its task
and tells by them which entry to read. Without a line it gets the beginning of the words.

Another line below an entry says where it comes from and when: from a thread, the console or a
person. It adds the time of the last change when something happened after the entry came
into the memory. It also says when the result of that thread is not brought in yet, or when
the thread was closed without it, since the entry can speak of work that nobody finds in the
project. An entry that is not in use says why in a line above that.

An entry opens in its row, as a point of a run does. While a person searches, the closed
rows show the whole text too, since what was found can stand at its end. What an entry was
made from is loaded when a person opens it. Its story begins with the agent that marked it.
On its way up the server moves a point from one level to the next. The story leaves these
steps out, since nobody decided them.

The entries in use stand in two parts. Those that are pinned go along with every task and
share a limit of characters. The agents look up the others. The page asks for each part by
itself. So the pinned ones stand first, however old they are, and each part can be long.

A person writes an entry, changes it, pins it or blocks it. `views/WhatToDo.tsx` holds the
buttons for that. Each of these decisions holds at once. The page says in a line what was
done, with a button that takes it back. The newest decision on an entry can also be taken
back later, in its story. The words of an entry can go into the instructions of the
project. The form there opens with them, and a person keeps the text or changes it.

A person also uses an entry again that is out of date, takes in a point that was left out,
and decides on an offered one before the coordinator does. The row says before that which
entries lose their place, or that none does. That can also be an offer on which nobody
decided yet, when the thread put it in the place of the point. The server works that out,
and the page does not follow the numbers of the entries by itself.

One entry has an address of its own. `views/OneEntry.tsx` shows it alone, so a link leads to
it however old it is and whatever state it has. It stays there when a person does something
with it. In the lists it would go to another one. When it waits for a person, the card
with the question stands there. Where a point names another one that stands on another
page, `views/LinkToPoint.tsx` leads there.

The part "What an agent gets as the directory" is folded too. The server gives the lines as
it writes them for an agent, so the page does not work them out by itself. It says how many
characters they take, how many entries do not fit and how many go along whole. When the lines
do not fit, an agent sorts the entries by subject. The part shows the subjects then, with the
time, the model and the tokens of the run that wrote them, and below them what came since. It
also says that a new one is being written, or that the newest run for it failed.

The part "Limits and archive" of the page is folded, since a person seldom needs it. It says
how much of the memory goes along with a task, and a person changes that there.

Below its entries the memory keeps an archive with what each agent marked. The same part says
how full it is. `views/ClearArchive.tsx` holds the way to
make room there. A first press shows what each of the two steps would remove, and the
button of a step names its number. The request sends back the mark `seen` that came with
these numbers. When the server refuses it, since others would go by now, the card says
that nothing was removed and loads the numbers anew. Nobody can take a removal back, so
there is no such button after it.

A full archive stops nothing. A line at the top of the page says that it is full, and its
button leads to the question what goes. The overview says it at the project. It does not
count as something that waits for a person.

Other places can still name a point that a clearing removed. The page then says so in its
place: at an address with the number of a point, in the timeline of a run, and where a
point names another one. A run that goes on loses nothing, so the timeline says it only of
a run at its end.

In an archived project nobody changes the memory, so its entries and its notes have no
buttons. The same holds at a server of an earlier version.

A memory without an entry says how something gets there. A server that is older than the
page knows no memory, and the page says that too.

## The notes of the coordinator

The coordinator of a project keeps notes for its later runs. A note is a point of the memory
that only the coordinator and a person read. Nobody releases it. The page of the memory shows
the notes in use below the entries, each by its first line with who changed it last. A person
writes one there, changes one and removes one. A note that was removed comes back with the
button beside what was done last, or later with the button on its own page.

The server gives all notes in use at once. It leaves them out of its search and of the
numbers beside the filters. So the page itself looks for the words of the search in them.
It hides them when a person picks a kind or another state.

`views/NotesInMemory.tsx` holds this part, and `views/OneNote.tsx` one note in it. The
address of a note has the form of that of an entry. The console names the notes beside the
talk, and each name leads to the page of that note.

A turn of the console and the timeline of a run say which notes the coordinator wrote,
changed or took back. The tools that change a point also change a note, and the answer of
the server tells which of the two it was. In earlier runs a note had a name and tools of its
own. The page still has words for those.

## The points on which a person decides

A person decides on every point of a project whose settings say so. In another project the
coordinator decides and asks a person when it is unsure. Such points stand among what waits
for a person: on the page for that, on the overview and in the console. On the page of the
memory they stand under "Offered", in front of those that wait for the coordinator.

The card of a point names each entry in use whose place it would take, or says that no entry
loses its place. A person takes the point in, leaves it out, lets the old entry hold too, or
writes the entry in other words. When the point speaks against the instructions of the
project, a person can change those in the card. The points of a thread about which nobody
asks a question share one card, with a verdict for each. The overview counts such a card
once, while the server counts its points.

The card goes away with the decision. The page says in its place what was done, with a button
that takes it back. `views/doneLast.ts` keeps that until the person leaves the page. The
first decision on a point holds. When somebody else was faster, the page shows what the
server answered, also when the card is gone by then.

## The attachments and the results of a project

Attachments are what a person gives a project for its agents: files and links. Each of the
two has a page of its own, with its list, its forms and what the server says to
them. The button at the head of the page adds one. Results are the files that agents saved.

The files of each side come in parts, the newest first. A person finds one by its name, and
a result by the title of its thread too. At the end of the bar a person picks one kind of file
or the order of the names. The server filters and sorts them. Links come with the project, at
most 20. The page itself finds one by its name or its address.

The words go along when a person goes from the files to the links. The numbers at the tabs
are those of all and do not follow the words. When nothing fits on one of the two pages, the
line there says what fits on the other one and leads there.

A link leads to a source from outside that the agents may read, such as a page or a public
Git repository. An agent is told the names and not the addresses. The coordinator is told
both, since it adds and removes links. A turn of the console says so then, with the address,
and the name leads to the links of the project. The name of a link opens the address in a
new tab, and the address stands below it. A mark at a link lets its address lead inside the
network of the worker.

`views/linkRule.ts` holds the rules for a link as the server has them. Each link is changed
by a request of its own. So a page that is open for long does not undo what the coordinator
did meanwhile.

A file belongs to one of two sides, and the first save of its name decides which. What a
person gave the project is an attachment. What an agent saved is a result. Each side has a
page of its own, and the server lists it by itself. It also says at each file where that
belongs. `sideOf` in `live/files.ts` reads that.

A page lists the newest version of each file, with its size, its kind and its time. A result
also says who saved it: a person, the coordinator in a run of the console, or the thread of
an agent. The versions of a file are loaded when a person asks for them. The name of a
file and of each version is a download, and a button opens the preview. A file that no page
can show has a button for its download instead.

A person adds a file with a form. The name of a file is one word with an ending, and
`views/fileName.ts` holds that rule as the server has it. For a name with spaces or marks
the form offers one that fits, and a person can change it. A name that a result has is
refused, since a name stands once in a project. The form asks the server whether a file has
the name. It checks the name and the size before it sends. How much all files of a project
hold together is known to the server alone, and the form shows what the server answers.

Each file has a form for its next version, on both pages. A result with a version of a
person stays a result.

A version of a result can be a copy of a file in the repository. The server tells the path
of that file then, and the row and the list of the versions name it. A line above the
results says that a change here does not reach the repository. So do the form for the next
version and the question before a file goes. `views/copies.ts` holds these words.

A file is removed after a question, since it goes with all its versions. The coordinator
removes a result too when the owner of the project asks for it. A turn of the console says
so then, with what the server answered.

The page of the results has a row of tabs below the tabs of the project. The first tab holds
the saved files. A project with a repository has a second one, which shows the repository in
a small way. A project without a repository has the row with the first tab alone. The address
of the second tab shows the saved files in such a project.

The second tab shows the pack that the card of the download uses: the files of one commit,
as a worker packed them last. Its card names the state and has the download of it. A person
chooses there what is packed next: where a new thread starts, a branch, a tag, or a commit by
its hash. The branches and the tags are those that the last worker named, and the card says
when that was. A new pack takes the place of the one before. The tab shows no history and no
difference. `blocks/Tree.tsx` draws
the tree. The server gives one level of a folder at a time, so a folder is asked for when a
person opens it for the first time. A level names at most 1000 entries, and the tree says
how many are missing. A new pack begins the tree anew.

A file of the pack opens in the window that the other files use, and it has a download. Its
address names the path and the commit. A file whose kind the server does not know is tried
as a text, since most files of a repository are that. A picture and a PDF above 20 MB have
the download alone. A link of the repository is named, and nothing opens it.

Each of the two tabs has a download of its own. That of the first stands in the head of the
page and hands out every result as one archive, when there is a result. That of the second
stands in the card and hands out the packed state that the tree shows, while a pack is
ready. The download of the whole project stays in the settings.

A field for a text has a button with a plus for files. A file also comes by pasting it
or by dropping it on the page. The text waits until each file is at the server. The chat,
the console, the next task of a thread, a message to an agent and an answer to a question
take files this way. In a project they become its attachments.

## The files that a run saved

The pages of a thread and of a console show each file that a run saved as a card below the
answer. In the console these are the files that the coordinator saved itself, and those of
the threads for which it was woken. The card of such a file names its thread. A name has one
card in a turn, with the newest version of that turn.

A picture is shown itself, whole and on a light ground, since a drawing often has dark lines
and no ground. A text shows its first lines, and a Markdown text is formatted. A web page
shows the text that it is made of. Every other kind has a sign with the ending of its name.
The same sign stands in the place of a picture or a text that cannot be shown.

What a card shows is loaded when the card comes near to what a person sees. Its place has its
height before that, so nothing moves. The page reads the beginning of a text and gives the
rest of the request up. A drawing is shown as a picture, so a script in it does not run.

Four files have a card. When there are more, the newest four have one, and the others stand
in a list that unfolds.

`blocks/Exhibit.tsx` is the card and knows nothing of files. `views/FileCards.tsx` fills it.
`views/fileKind.ts` holds the words, the colour and the look of each kind.

A turn of the console also says which file the coordinator could not save, and why.

## The preview of a file

A picture, a text and a PDF have a preview. It is a window above the page with the name of
the file, its download and what is in it. A button opens it, at a card and on the pages of the
attachments and the results. At a card a click on what it shows does the same. Every other
kind has the download alone.

A picture is as large as the window allows and no larger than it is. A drawing has no size of
its own, so it fills the window. Of a long text the first 200 kilobytes stand there, and a line
says so. A PDF needs a viewer in the browser. Where there is none, it has no preview.

The server hands a PDF out as a download, and no page can open that. So the page loads it and
gives it an address of its own, with the type of a PDF. A picture never gets such an address.
A script in a drawing would run there with the rights of the page, once a person opens it in a
tab. The frame with the viewer has no `sandbox`, since the browser starts no viewer then.

`blocks/Dialog.tsx` is the window, and the search uses it too. Escape and a click beside it
close it, and the focus goes back to where it was. Inside the viewer the keys belong to the
viewer. The Tab key leads out of it, back to the first button of the window.

## Lists and the search

The server filters and counts. The overview asks it for the projects of one state
and for a part of a name or description. The page of the threads asks for threads by
state, by who opened them and by a part of the title. The pages with files ask for one kind of
file and for an order.

A list that can get long shows 20 rows at first. The line at its end says how much of it
stands there, as in "20 of 57", and a button brings 20 more. `blocks/LongList.tsx` is the one
place for that. It keeps how much a person asked for, begins anew with another filter and
gives the first new row the focus. In a talk the older ones come in above, so the line stands
there. What a person reads stays where it is then.

`live/pages.ts` reads such a list up to the number that a page asks for, with at most 100 rows
in one request. When something new comes in at the top, it reads as many more. So no row goes
away that a person has in sight.

The search over all projects and threads opens from the bar and with Ctrl and K, in a window
above the page. It finds names, titles and descriptions. It does not read tasks or what an
agent wrote. The arrow keys go through the hits, and Enter opens the first one.

These lists ask the server again at every key. An answer that arrives after the
text changed is dropped, so an older answer never stands in place of a newer one.

## What the pages keep up to date

One connection tells the open page what changed in the lists. `live/loaded.ts`
then loads what the change concerns. The page of a run has a connection of its own
for its events. So have the page of a thread and the console while a run of them
works. The numbers at the tabs begin with the last ones on the next page, so that the tabs
do not move.

The same connection says how far the answer of a model is. The page of a run shows it
at the request that waits, and a thread and a console at the run that works. There the
page also says how full the context of each agent at work is. The page of a run says it
for every agent. `live/signs.ts` counts the seconds on between two signs and drops one
that is older than 30 seconds.

The server gives the points of a run and of a thread in pages, the oldest first, and what
a project made from the points of a thread as well. `live/pages.ts` reads such a list to
its end before the page shows it. A part of it would leave out the newest points, and the
page could not tell a removed point from one that is still on its way.

The console and the page of a thread show the newest 20 runs until a person asks for older
ones. The console loads the events of each run that it shows, to say what the coordinator
did there. Both pages stay at their end while they grow, until a person scrolls up.
What a person opens there stays in sight from its beginning. In a narrow window the page
scrolls as a whole, and the field is its end then.

The coordinator is not woken for a thread in which persons work without it. It is told of
its end with the next run. The line "Told with it" below the text that began that run names
the newest of these threads. It opens to all of them.

The server ends a run of the console before it begins when its notices are past by then.
A person can take a run out of the line too. The run is stopped and has no event. The
console says of it that the coordinator did not read what stands above it, and the page of
a run says that no agent read the task.

What waits for a person there stands above the field for the next text. The console
says there how far the coordinator is with it, when it can deal with it too. In the
field the Enter key sends, and Shift with Enter makes a new line.

A command on which a person decides is shown as a whole on every page. One with more than
20 lines says how many it has. Only the owner decides on it. The page of a run and the page
of a thread show it to everybody who reads them, and say to the others who decides.

A question and a pause that waits for a person are shown to a user who only reads as well,
without the field for the answer and the button. That holds on the page of a run, of a thread
and of the console.

Except on the page of a run, the lists of what waits are for those who may act. So a thread
and the console take these cards from the run that works there. The field that shows how far
that run is follows it for its agents alone, so the page opens no further connection.
`views/followedRuns.ts` hands the agents to the page. A command on the page of a thread comes
from there for everybody. A run does not tell since when it waits, so the card takes that from
the list where the list holds the command.

Beside the talk of the console stand at most ten of the threads at work. Those that wait for a
person come first, then those that work. The page asks the server for ten threads of each
group, and not for the runs of the project. The line below them says how many more are open
and leads to the page of the threads.

The page of a run shows the agent that works until a person picks one. Whoever begins to
write to that agent, or to ask it for a compaction, has picked it too. So a text goes to
the agent that the field named when it was begun, and to no other one by itself. When that
agent ends, the text stays in the field and cannot be sent. A person can pick another agent
for it. The field at a run of a thread and of the console does the same, and belongs to the
agent at work again when it is empty. It stays there when the run ends, as long as something
stands in it. A button then puts the text into the field for the next task, below what stands
there. Files that were to go with it stay behind. A message that came too late for its run
has the same button.

An agent is paused while its model gives no answer for long. Its mark in the tree has two
bars in the place of the dot then. The mark has no colour, since nothing failed and nobody is
asked. The card of the agent says since when the model has given no answer and when the work
goes on by itself. When the money for the model is used up, its key was refused or the model is
not known, the work does not go on by itself. The mark has the colour of a question then, the
card says what a person has to put in order, and the agent stands among what waits for a
person. When several agents are paused for one of these reasons, the page "Waiting for you" has
one button for all of them.

A button lets a paused agent go on now. The page then waits for the server to say how
the agent stands. When the pause was over before, the page says so, and not as an error.
The timeline says when a pause began, with the error, and when it ended. When a person ended
the newest pause, its end names that person. The server does not say who ended an older one.
A thread, the console and a chat show the same text and button at a run at work, below the name
of the agent. The text says nothing of agents or providers, since a person in a chat need not
know them.

The page of a run folds the arguments and the result of a tool that are longer
than 6 lines or 400 characters. A call that failed is shown open. The arguments of the
tools that agents use most stand there one by one: a command as a command, a path as a
path, the new text of a change below the old one. Of a long command and a long task the
first lines are shown. `views/Called.tsx` names these tools. An argument that it does not
know stands below the others as name and value. The arguments of all other tools are shown
as the JSON that they are, and so is what was cut off. What the check said about a command
stands with its call. A result that says no more than that is left out.

The answers on the pages of a console and of a thread are shown as Markdown, with the
library `unified`, its parts for Markdown and the extension `remark-gfm` for tables. A line of
an answer stays a line, while the lines of a paragraph in a file flow on. HTML in an answer
is shown as text. A picture is not loaded, since the browser would then ask an address
that a model chose. Its address is shown in its place. Only an address that begins with
`http` or `https` becomes a link. It opens in a new tab. The timeline of a run shows the
result of an agent like that, and what a model says between its calls. There a character
that nobody sees is written out. All other texts of agents are shown as they are.

Some texts keep the library busy for minutes. So a text of more than 2,000 characters is
formatted in a worker of the browser, and the page stays free. `views/formatBeside.ts` gives
it there and ends the work on it after five seconds. Four texts are formatted at the same time,
and the others wait for their turn. A shorter text is formatted by the page itself and stands
there at once.

A text is shown as it is when its time is over, when the library fails at it and when the page
could not show what it becomes: more than 100 elements inside of one another or more than
200,000 parts. `views/markdownTree.ts` holds these two limits. A browser can end a whole page
that goes deeper. While a text is formatted, it stands there as it is too. In the first second
the page hides it, so that nothing flashes up.

`blocks/Guard.tsx` keeps the rest of a page when a part of it cannot be shown. Around each
page it keeps the bar, and the page says that it could not be shown.

The colours follow the system until a person picks light or dark in the menu at the
foot of the bar. The browser keeps that choice.

This folder is not a Python package and not a member of the Python workspace.
