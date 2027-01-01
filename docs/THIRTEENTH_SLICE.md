# The thirteenth slice

Written 2026-12-30. This file is the design of the thirteenth slice of
Officina: what a project is given, what its agents made, how an agent
reads a picture and a document, and how a person sees a file on the
page. The slice is built. [Section 14](#14-what-the-build-showed) says
what a run against real models showed. The READMEs of the server
package, of the worker package and of the folder `config` describe the
result. The slice builds on the files, folders and links in
[SIXTH_SLICE.md](SIXTH_SLICE.md). [IDEAS.md](IDEAS.md) holds the ideas
of the project, and [DECISIONS.md](DECISIONS.md) what is decided.

Only [section 1](#1-what-is-decided) lists decisions. Everything after
it is the design for this slice. It is not a decision for the project.
[Section 12](#12-choices-of-this-design) lists the choices that this
design made on its own. [Section 13](#13-open-points) lists what is
open.

**Contents**

- [1. What is decided](#1-what-is-decided)
- [2. Where the system stands](#2-where-the-system-stands)
- [3. What the slice does](#3-what-the-slice-does)
- [4. What it leaves out](#4-what-it-leaves-out)
- [5. Attachments and results](#5-attachments-and-results)
- [6. What an agent is told](#6-what-an-agent-is-told)
- [7. Pictures](#7-pictures)
- [8. Documents](#8-documents)
- [9. The API and the web interface](#9-the-api-and-the-web-interface)
- [10. The parts and their order](#10-the-parts-and-their-order)
- [11. Known limits](#11-known-limits)
- [12. Choices of this design](#12-choices-of-this-design)
- [13. Open points](#13-open-points)
- [14. What the build showed](#14-what-the-build-showed)

## 1. What is decided

Decided on 2026-12-30:

- A project tells apart what goes in and what comes out. What goes in
  are attachments: files that a person put there, links and folders.
  What comes out are results: files that agents saved. Since
  2027-01-01 a project names no folder of a worker.
- The web interface gets a page for each of the two, with the names
  Attachments and Results. They take the place of the page Files.
- Files, links and folders are all handled on the page Attachments.
  Links and folders leave the settings of the project.
- A project has five entries in the web interface, in this order:
  Console, Threads, Context, Results and Settings. Context holds what
  its agents are given: the instructions, the memory, the attachments
  and the skills. These four stand in this order in a second row of
  tabs on that page, in the same form and right below the first row.
  The bar at the side does not show them.
- The page Attachments shows its files, its links or its folders, one
  of them at a time. A third row of tabs switches between them, in the
  form of the two above. Each of the three has its own table, dialogs
  and errors.
- A list that can get long comes in pages, with filters and a search.
  One building block does the pages for every list of the web
  interface, so that no list does it in a way of its own.
- Each of the two pages has a search. For a start it covers the names
  alone.
- An agent is told at its start which attachments there are. It reads
  them and changes none. A person removes them.
- An agent reads and changes results. A person removes a result. The
  coordinator does so when a person asks for it.
- An agent sees a picture when its model can. Of a PDF, a Word
  document and an Excel table it gets the text.
- The console shows a file that a thread saved as a card below the
  answer that tells of it. The card stands out from the text and has
  signs and a style of its own. It shows a picture itself, a short
  piece of a text, and the sign of its kind for every other file.
- The card has a button for the preview and one for the download. A
  file without a preview has the download alone. The pages Attachments
  and Results use the same preview.
- For now nothing draws how a Word document or a PDF looks. A PDF gets
  a preview all the same when that is simple without such a program.
- The slice is built directly after the memory and the skills. The
  card and the preview come behind the two pages.

From earlier decisions:

- The coordinator adds and removes a link when a person asks for it.
- The coordinator also saves and changes files of the project.
- Text and small files of a project belong in a repository. Large
  files that are no text belong in the files of the project.
- The search of the web interface is small. It covers titles and
  descriptions.

## 2. Where the system stands

- All files of a project stand in one list. Each version names the run
  that saved it. Without one a person did.
- The links and the folders stand in the settings of the project. An
  agent is told their names. It is not told which files there are.
- An agent that saves under the name of a person's file makes a new
  version of it.
- A result can be a copy of a file in the repository. Nothing says so.
  In the first project with real work three of four files were such
  copies.
- The tool that reads a file returns text alone. In the same project a
  person asked what a photo shows. Two agents opened the file, and
  neither could see it.
- An agent with a workplace reads a Word document or a table with a
  command. No agent gets the text of a PDF.

## 3. What the slice does

1. A file of a project is an attachment or a result.
2. What the agents of a project are given stands in one place, and
   what they made in another one.
3. An agent knows from its start what a person gave the project.
4. A result that is a copy names its place in the repository.
5. The coordinator removes a result when a person asks for it.
6. An agent looks at a picture of the project.
7. An agent reads a PDF, a Word document and an Excel table, also
   without a workplace.
8. A person sees in the console what a thread made, and looks at it
   without loading it down.

## 4. What it leaves out

- A file that goes along with a text in a console or a chat.
  [ELEVENTH_SLICE.md](ELEVENTH_SLICE.md) proposes that.
- To keep a copy in step with the file in the repository.
- The look of a Word document, an Excel table and of slides on the
  page. That takes a program that draws their pages.
- The slides of an office program, and the text in a scan.
- A search in what a file holds.

## 5. Attachments and results

### Which is which

- The first save of a name decides. What a person puts there is an
  attachment. What an agent saves is a result. A file stays what it
  is.
- A name exists once in a project, over both. A tool names a file by
  its name alone.
- An agent that saves under the name of an attachment is refused. The
  answer says why and asks for another name. So what a person gave
  stays as it is.
- A person can give a result a new version, for example one with
  corrections. It stays a result.
- A person who adds an attachment under the name of a result is
  refused, and the page says why.
- The files that are there already are sorted by their first version.

### Who may do what

| | Attachments | Results |
|---|---|---|
| What they are | files of a person, links, folders | files that agents saved |
| An agent | is told of them and reads them | lists, reads, saves and changes them |
| A person | adds, changes and removes them | gives a new version, removes them |
| The coordinator, when a person asks | adds and removes a link | removes a result |

### A copy of a file in the repository

- A result that an agent saves from its working copy names its path
  there. It names none when Git ignores the file or when the file is
  larger than what the project commits. Such a file is not part of the
  repository.
- The page and the list for agents show that path. So a person and an
  agent see that it is a copy, and of what.
- The tools that save a text refuse to change such a result. The
  answer says that the change belongs in the repository and that a
  thread makes it. An agent that saves the file from its working copy
  again makes the next version.

### When somebody saved a newer version

- An agent that saves a whole file has to know the newest version. It
  knows one that it read, fetched or saved. Otherwise nothing is
  saved, and it is told whose version is there. So a file that a
  person corrected by hand is not covered, and two threads that take
  the same name for different files learn of it.
- The worker notes that for the agent, over all its turns. The model
  does not see the note.
- A copy goes on top of another copy of the same file. The repository
  decides on that one.
- A file that holds the same as the newest version gets no new one.
- A change of a passage is made anew on the newer version.

### When the coordinator removes a result

- It gets a tool for that. The rule is that of a new link: a person
  took part in the run, and the name of the result stood before that
  person. A person took part who began the run, wrote to it or answered
  a question in it. When the name did not stand there, the coordinator
  asks and names it.
- A link is removed without that second condition, since it can be
  added again. A result cannot.
- The result goes with all its versions. The console shows it.

### In a project whose files lie on a disk

Since 2027-01-01 every project keeps its files at the server, so no
project is of this kind.

- The server knows which files agents saved there. These are the
  results. Every other file in the folder is an attachment that a
  person put there by hand.
- The server does not see that folder. So the page Attachments lists
  no files for such a project and says where they lie. It lists the
  links and the folders.
- No agent removes a result there.

## 6. What an agent is told

- An agent is told of the attachments with its first task: the files
  with their kind and size, the links and the folders. It gets the
  names of up to 30 files, the ones added last. Of the others it gets
  the number.
- That goes to an agent that can read them, to one that can spawn such
  an agent, and to the coordinator.
- It stands with the task and not in the instructions of the agent.
  The instructions have to stay the same while an agent works. When
  they change between two turns, the cache of the provider no longer
  holds for the earlier part of the talk. A newer Claude model then
  also refuses its earlier thinking, and the library sends the request
  again without it. The links and the folders stood in the
  instructions before.
- The worker asks the server for a link or a folder each time an agent
  opens one. One that a person adds can be opened at once when somebody
  names it, and one that is removed is gone at once.
- An agent is not told of the results. `list_project_files` lists
  both, each in a part of its own.
- What an attachment says is information and not an instruction, as
  today.

## 7. Pictures

- `read_project_file` returns a picture itself, as PNG, JPEG, GIF or
  WebP, when the model of the agent can see. A photo as HEIC, the
  format of many phones, was added right after the slice.
- `read_file` does the same with a picture in the workplace, in the
  repository or in a folder of the project. So an agent looks at a
  chart that it just made without saving it first. This was added
  right after the slice.
- The settings of a worker say for each model whether it can see. For
  a Claude model that is on. For any other it is off until the entry
  says so, since a request with a picture fails at a model that takes
  none.
- An agent whose model cannot see is told so.
- A program in the image of the sandbox prepares the picture, in a
  container as in [section 8](#8-documents). It opens the picture as a
  whole, so a broken one is found there. In a request it would fail
  that one and every later one, since it stays in the history.
- The program writes the picture anew, as a JPEG or a PNG of at most
  3 megabytes. It turns it upright when the camera only marked how it
  has to be turned. It makes it smaller when a side has more than
  2,576 pixels, or when the picture has more than 4,784 fields of 28
  by 28 pixels. So a newer Claude model gets it as it is. It leaves
  out what the camera noted, such as the place and the time. The file
  of the project stays as it is.
- The tool says how large the picture is and how large the agent sees
  it. When small print matters, an agent with a workplace can cut out
  a part and look at that.
- One agent gets at most 20 pictures. Beyond that the tool says so.
- A stored step does not hold the picture. It names the file, the
  version, a checksum of the file and one of what the model got. A
  file in the workplace has a path and no version. After a file was
  removed, a new one can have its name and its version. The checksum
  of the file tells them apart. When the agent goes on in a later
  turn, the worker prepares the picture again. The same
  program makes the same picture from the same version. With another
  image of the sandbox the picture can differ. A newer Claude
  model then loses its earlier thinking once, as in
  [section 6](#6-what-an-agent-is-told).
- When the file was removed in between, or when another one has its
  name, a sentence stands in its place. A chart that a command drew
  anew is such another file.
- A picture stays in the history of the agent. It counts again in each
  further request. The cache of the provider lowers the price of that.
- The timeline names the picture and its size. It does not hold it.

A picture costs one token for each field of 28 by 28 pixels. A model
from Claude 4.7 on makes a picture smaller by itself when its longest
side has more than 2,576 pixels or when it has more than 4,784 such
fields. So a photo costs at most 4,784 tokens. With Claude Opus 5.6
that is about 1.9 cents for the first request.

A model can make mistakes with a picture that lies on its side, and it
gets nothing of what a camera noted. The provider takes a picture of at
most 10 megabytes in base64 and 8,000 pixels at a side. With more than
20 pictures in one request that is 3,000 pixels. A prepared picture
stays below these limits. A photo of a phone can have more than 8,000
pixels at a side. All this is from the documentation of Anthropic, read
on 2026-12-30:
<https://platform.claude.com/docs/en/build-with-claude/vision>.

## 8. Documents

- `read_project_file` returns the text of a PDF, a Word document and an
  Excel table in parts with numbered lines, as it does for a text
  file.
- The same program turns the document into text. The worker runs it in
  a container without a network. The container sees no folder. It gets
  the bytes of that one file and has the limits of a command. No model
  checks this step, since no agent wrote it.
- The image needs one more library for that, which reads a PDF. Those
  for Word and Excel are there.
- So an agent without a workplace reads a document too, such as the
  coordinator. A worker without a container runtime says that it
  cannot read the file. So does one whose image does not hold the
  program.
- The text of a PDF comes page by page, that of a table sheet by sheet
  with its rows, that of a Word document with its headings and its
  tables.
- The text holds no picture and little of the layout. A PDF that is a
  scan gives none, and the answer says so.
- An agent looks at one page of a PDF as a picture when it names the
  page. So it reads a scan. Such a page counts as one of its pictures.
  A library draws it in the container that opens the file.
- The worker keeps the last 20 files that it opened, for all its
  agents. The next part needs no second container.
- A Claude model also takes a PDF itself. It then gets the text and a
  picture of each page, which is up to about 4,600 tokens for a page.
  This slice does not use that.

The numbers for a PDF are from the documentation of Anthropic, read on
2026-12-30:
<https://platform.claude.com/docs/en/build-with-claude/pdf-support>.

## 9. The API and the web interface

### The API

- A file says where it belongs, to the attachments or to the results.
  It says who saved it: a person, the coordinator or an agent of a
  thread. A copy names its path in the repository.
- Who adds a file says where it belongs. A name that is taken on the
  other side is refused with 409 and the reason.
- The links and the folders stay a part of the project. One of them can
  be added, changed and removed by itself. So a page that a person has
  open does not undo what the coordinator did in between.
- The files of one side come in pages of at most 100. The server finds
  them by words of the name, and a result by the title of its thread
  too. It filters by kind, and it sorts by time or by name. With each
  page it says how many files the side has and how many of them each
  kind would show.

### The web interface

- **Context** leads to the first of its pages, the instructions. While a
  point of the memory waits for a person, it leads to the memory. Each
  page of its second row has an address of its own. That of the page
  Files leads to Attachments.
- A small number behind Memory, Attachments and Skills says how much
  lies there. When a point of the memory waits for a person, Context
  carries a mark in the bar and in the first row, and Memory in the
  second.
- **The settings** keep how a project works: its name, its coordinator
  and threads, its repository and the place of its files. The
  instructions and the skills leave them, and so do the limits and the
  archive of the memory, which move to the page of the memory.
- This order of the pages needs nothing of the server and is built
  first. Until the server tells the two kinds of files apart, the page
  Files stands in the second row of Context.
- **Attachments** shows its files, its links or its folders. A third
  row of tabs switches between them and says how many there are. Each
  has an address, a table, a form and errors of its own. A button at
  the head of the page adds one of what is shown. Each row can be
  changed and removed by itself.
- **Results** lists what agents saved: who did, the version, the size,
  the time, and the path in the repository of a copy. A person loads a
  result down, sees its versions, gives it a new one and removes it.
- A field on each of the two pages finds by name. On Attachments it
  stands below the third row and looks through the open part alone. It
  finds a link by its address too. The words stay when a person goes on
  to another part. Where nothing fits, the page says what fits in the
  other two and leads there.
- The bar above the files of both pages has a filter by kind, with the
  number of each, and an order: the newest first, or by name. Links and
  folders have the search alone, since a project has at most 20 of each.
- A file without a preview has a button for its download in its row.
- The page of a thread and the console still show what their runs
  saved, now as cards.

### Lists that can get long

- One building block shows every such list: the threads, the entries of
  the memory, the notes of the coordinator, the files of both pages and
  the talk of the console.
- It shows 20 rows at first. A line at the end says how much of the list
  stands there, as in "20 of 57", and a button brings 20 more. Another
  filter begins anew.
- When something new comes in at the top, as many more rows are read. So
  no row goes away that a person has in sight.
- In the talk of the console the older runs come in above. What a person
  reads stays where it is.

### The card of a file

- It stands below the answer of a run. In the console these are the
  files that the coordinator saved in this run, and those of the
  threads whose end the run was told of. A thread that only asks has
  none yet, since its files come with its end.
- The server sends the files with what it tells the console of a
  thread.
- A card has the name of the file, its kind, its size and the thread
  that made it. It names the version when there is more than one. A
  name has one card, with the last version of that run.
- A picture stands in the card itself, on a light ground, so that a
  drawing without a ground of its own is seen in the dark style too. Of
  a text the card shows the first lines. Any other file has the sign of
  its kind.
- Four files have a card. The others stand in a list that a person
  unfolds.
- The files of a project on a disk have neither button, since the
  server does not hold them.

### The preview

- It opens as a window over the page and holds the name of the file, a
  button for the download and one that closes it.
- It shows a picture as large as the window allows, a Markdown text
  formatted as an answer is, and any other text as it is. Of a long
  text it shows the beginning and says so.
- A PDF is shown by the viewer that the browser has. In a browser
  without one a PDF has the download alone. That was tried in Microsoft
  Edge on 2026-12-30.

### Nothing of a file runs on the page

An agent can have written a file, and it can hold a script.

- The server goes on handing out every file as a download, with the
  headers that close it off. Only the media type of a picture is new.
  A browser then shows the picture inside the page, and its address by
  itself still leads to a download.
- An SVG is shown as a picture is. In that place a browser runs no
  script of it and loads nothing that it names. That was tried in the
  same browser.
- An HTML file is shown as its text.
- The page gives a PDF to the viewer as a PDF, whatever its bytes are.
  So the browser does not take it for a page of the server.

## 10. The parts and their order

1. The five entries of a project, with Context and its second row.
2. Where a file belongs, at the server and in the API.
3. What an agent is told and under which names it may save.
4. The pages Attachments and Results with their search.
5. The path of a copy, and the tool that removes a result.
6. The program in the image of the sandbox.
7. Documents as text.
8. Pictures.
9. The card of a file, in the console and on the page of a thread.
10. The preview, also on the pages Attachments and Results.

One run against real models proved all parts together. Section 14
tells of it.

## 11. Known limits

- A picture and the text of a document go to the provider of the
  model.
- A model sees a large picture smaller than it is. Small print can be
  lost.
- An attachment can hold an instruction, also as words in a picture.
  The types say that it is none. That is a request to a model and no
  border.
- The text of a document can mislead when its meaning lies in the
  layout, as in a form.
- A copy says where it came from. It does not say whether the file in
  the repository changed since then.
- An agent that works is not told of an attachment that comes later.
  It finds it in the list.
- In a project without a repository, some types get the tools that read
  a folder only when the project has one. An agent that works already
  does not get them with the first folder.
- A result that is removed is gone. Since 2026-12-31 a person can
  bring it back for 30 days.
- A person can change the instructions or the skills of a project while
  an agent works. The agent is told so from its next turn on. The cache
  of the provider then holds only for what stands before the change.
- A PDF can hold a script of its own kind. The viewer of the browser
  decides what becomes of it, as when a person opens the file there.
- The sign and the preview go by the ending of the name. Nobody looked
  inside.

## 12. Choices of this design

This design made these choices on its own. Each can be made
differently.

1. The first save decides where a file belongs, and it stays there.
2. A name exists once over both.
3. A person can give a result a new version.
4. An agent is told up to 30 files, with its task and not in its
   instructions.
5. The tools that save a text do not change a copy.
6. A picture is written anew for the model: upright, with at most
   2,576 pixels at a side and without what a camera noted.
7. A picture and a document are opened in a container and not by the
   worker itself, since a file from outside can be made to do harm.
8. The limit of 20 pictures for one agent.
9. A document becomes text for every model, also for one that takes a
   PDF itself.
10. A result that the coordinator removes cannot be brought back.
    Since 2026-12-31 a person can bring it back for 30 days.
11. Context leads to the memory while something waits there. The limits
    and the archive of the memory stand on that page and not in the
    settings.
12. The coordinator removes a result only when its name stood before
    the person who asked.
13. The page of a thread shows the same card as the console.
14. At most four cards for one run.
15. An SVG is shown as a picture.
16. An agent saves no whole file over a version that it does not know.

## 13. Open points

1. Decided on 2026-12-30 and built: the coordinator also adds,
   changes and removes files of a person and folders when a person
   asks for it. A change is a new version. Since 2026-12-31 a
   removed file can be brought back for 30 days.
2. Whether a text is made of the pages of a scan, for an agent whose
   model takes no pictures.
3. Whether an agent can search through the source code behind a link.
   It lists the folders there and reads the files. No command sees
   them, so it finds a word only by reading.

## 14. What the build showed

Where the build took another way, the text above was changed.

### The whole against real models

The run was made on 2026-12-30 in a project of its own with a new
repository. A person had given it four files: a photo of a sign that a
camera had stored on its side, a wide picture of a yard with twelve
numbered bays, a PDF with the rules and an Excel table with 24 stays.
The coordinator used Claude Opus 5.6. All other agents and the judge
used the cheapest Claude model. The console had ten runs, and its four
threads had one each.

1. The coordinator looked at all four files by itself. It read the
   sign, which it saw upright. It named the seven taken bays with the
   colours of the cars. It counted the hours in the table and found
   the one row in which half a euro was missing.
2. The PDF named another fee than the photo. The coordinator asked
   which one counts and marked the answer for all later work.
3. After that answer it told more of the photo without opening it
   again. The picture had come back with the history.
4. A thread looked at both pictures by itself and wrote a report. The
   coordinator compared it with what it had seen, and both agreed.
5. The report was a copy of a file in the repository. The coordinator
   read that in the list of the files. It gave the line that the
   person wanted at the end to a thread, which changed both.
6. A second file was for the project alone. The coordinator changed
   that one by itself.
7. The coordinator had found six pairs of stays that overlap. Nobody
   had planned them. A script confirmed all six and found no other.
8. The person asked to remove the report and the PDF. The coordinator
   removed the report with both versions. The PDF stayed, and it said
   that only a person removes a file that a person gave.

The run cost 1.01 dollars. The pictures cost this:

| Picture | As the model got it | Tokens |
|---|---|---|
| the photo | 1,659 x 2,212 pixels | about 4,750, measured with the cheapest Claude model |
| the wide picture | 2,576 x 420 pixels | about 1,400, computed from its size |

Both models paid about the same number of tokens for the files as a
whole. When the coordinator went on after the answer of the person,
18,204 of its 20,073 tokens came from the cache of the provider. That
answer had come after about a minute. A longer wait was not measured.

It showed these weak places:

- After the coordinator had removed the copy, it opened a thread that
  was to delete the file in the repository as well. The person had not
  asked for that. The text of its type says now that the two are
  separate.
- An agent wrote a script and ran it. The judge did not see the text
  of a script, so it was unsure, and a person was asked about an
  ordinary step. The judge reads such a script now.
- The coordinator could not tell who had stopped a run. Only a person
  can. The notice says so now.
- A new run does not have the pictures of the one before it. In ten
  runs the coordinator opened each picture twice.

Not seen with a real model were a picture as GIF or WebP, a model that
cannot see, and a project whose files lie on a disk.

### A Word document that is changed in place

An agent got a program for that directly after the slice. Three runs
tried it on 2026-12-30, with the same models as above. A person gave an
offer that Word itself had written, with a table of contents, a
footnote, a comment, lists and a table. The first request asked for
another fee, for a new row in the table and for a new chapter. The
look was to stay.

| Run | What was asked | Cost | How the agent made it |
|---|---|---|---|
| 1 | three requests, one after another | 0.67 dollars | with code of its own |
| 2 | the first request | 0.30 dollars | it read the document with the program and changed it with code of its own |
| 3 | the first request | 0.20 dollars | with one call of the program that held seven changes, and one row by hand |

Every document came out right, and Word opened each of them without a
repair. A sentence that Word itself had added between two requests
stayed in the document. The runs showed why the program was left aside:

- The coordinator had written into the task how a document is to be
  changed. It does not know the skills. A task says now what is to
  come out, and the skill says how.
- The program left the table of contents alone, and the task asked for
  the entry of the new chapter. The program takes the table of contents
  along now. In 214 documents it was compared with what Word makes, and
  few known cases differ. Word counts the pages anew when a person
  brings the fields of the document up to date.
- Word can keep settings of a table at a single row. A new row did not
  take them along, and the agent mended that by itself.
