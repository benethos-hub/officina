---
name: word-document
description: Makes a Word document (.docx) from a text in Markdown, and changes one that exists. It replaces text, adds and removes paragraphs and chapters, and changes tables, while the rest of the document stays as a person left it. Use it when a task asks for a Word file, for a report, a letter or a handout that a person opens in an office program, or for a change in such a file.
license: MIT
metadata:
  officina-python-packages: python-docx
---

# Make or change a Word document

The skill has two programs. `make_document.py` makes a new document. `change_document.py` changes one that exists. The folder `scripts/word` holds the parts of both, and you need not read them. The last section says what neither can do.

Work with these programs, also when your task describes another way. Do not unpack the document and do not change the files in it. Word keeps much there that a change by hand breaks, and the programs know it.

## Make or change

- **Change** the document when there is one already: a file of the project, or one in the repository. That holds also when an agent made it. A person may have worked on it since, and a new document would lose that.
- **Make** a new one when there is none, or when the task asks for a new one.
- A document can serve as a model for a new one, such as a letter with a letterhead. Then change a copy of it and save that under a new name.

Look at the files of the project before you decide. Which file you write to depends on where the document lies:

- **A result of the project:** save it under its own name. It gets a new version. That is right also when a person saved the last one. Begin with the newest version.
- **An attachment:** it stays as it is. Save your work as a result under another name, and say so in your answer.
- **A document in the repository:** change it in your working copy and commit it.

## Make a document

1. Write the text as Markdown into a file in the part `temp`, for example `report.md`.
2. Run the program. It takes the Markdown file and the document that it makes. A command begins in your working copy, or in the part `temp` when the project has no repository. These paths are right in both:

   ```
   python ../skills/word-document/scripts/make_document.py ../temp/report.md ../temp/report.docx --title "Takings in November"
   ```

   `--title` puts a title above the text and into the properties of the file. `--language` sets the language for the spelling check, as in `--language de`. Without it that is English.
3. Read what the program prints. It lists the headings with their levels, each table with its rows and columns, and the pictures. A line that begins with `Left as text` names what it did not understand, with the line of the Markdown file. Mend that there and run the program again.
4. Save the document with `save_result` and name it in your answer. It does not belong in the repository, unless the task says so.

### What the Markdown can hold

| In the file | In the document |
|---|---|
| `#` to `####` | headings of four levels |
| lines behind `-` or `1.` | lists, up to three levels deep |
| a table with a line of `\|---\|` below its head | a table. Its head stands again on each page. |
| `**bold**`, `*italic*`, `` `code` `` | the same |
| a block between three backticks | text in a font of fixed width |
| lines behind `>` | a quotation |
| `[words](address)` | a link |
| `![caption](picture.png)` in a line of its own | a picture as wide as the text, with the caption below. The path begins at the Markdown file. |
| `---` in a line of its own | a new page |

## Change a document

1. Bring the document into the part `temp` with `fetch_project_file`, unless it lies in the repository.
2. List its blocks. Each paragraph and each table has a number:

   ```
   python ../skills/word-document/scripts/change_document.py ../temp/report.docx
   ```

   In a long document the texts are cut. `--blocks 12-30` shows these blocks whole.
3. Write all changes into one file in `temp`, for example `changes.json`:

   ```json
   [
     {"replace": "100 EUR", "with": "120 EUR"},
     {"table": 8, "row": 3, "column": 2, "text": "120"},
     {"after": 12, "add": "## Risks\n\nThree of them matter."}
   ]
   ```

4. Run the program with the document, the changes and the name of the new document. The old one stays as it is:

   ```
   python ../skills/word-document/scripts/change_document.py ../temp/report.docx ../temp/changes.json ../temp/new.docx
   ```

5. Read what it prints. It shows each place before and after the change. When one change does not fit, it makes none and names every wrong one. Mend these in the file and run it again.
6. Save the new document. `save_result` takes the path `new.docx`, the place `temp` and the name `report.docx`. In a repository put it in the place of the old one, as with `mv ../temp/new.docx docs/report.docx`, and commit.
7. When `save_result` says that somebody saved a newer version meanwhile, go back to step 1. Your changes can stay in their file. List the blocks of the newer document and correct the numbers.

### The changes

| Change | What it does |
|---|---|
| `{"replace": "100 EUR", "with": "120 EUR"}` | gives a passage other words. It has to stand there once. `"in": 7` looks in block 7 alone, and `"everywhere": true` changes it in every place. |
| `{"block": 7, "text": "Risks in winter"}` | gives a paragraph, a heading or an item another text |
| `{"table": 8, "row": 3, "column": 2, "text": "120"}` | gives a cell another text |
| `{"table": 8, "after": 3, "add": [["May", "120"], ["June", "95"]]}` | adds rows behind row 3 |
| `{"table": 8, "remove": [4, 5]}` | removes the rows 4 to 5. A single row is `4`. |
| `{"after": 12, "add": "## Risks\n\nThree of them matter."}` | adds Markdown behind block 12, and with `0` in front of everything. The table above says what it can hold. |
| `{"remove": [18, 22]}` | removes the blocks 18 to 22. A single block is `18`. |

- Every number is the one of the list, before any of the changes. Do not count on.
- For `after`, `block`, `remove` and `in` you can name a block by words that stand in no other one, as in `"after": "Costs"`. `in` also takes the name of another place in the list, such as `header 1`.
- `"chapter": true` beside `remove` takes a heading with all that stands below it. Beside `after` it goes to the end of the chapter with that heading.
- What you add looks like the text around it. `"like": 7` beside `add` gives it the look of block 7.
- An item goes on with the list in front of it, on the level of the item there. Two blanks in front of it put it one level lower. With `like` it takes the level of another item.
- Only what you add is Markdown. `with`, `text` and the rows of a table are plain, and they take the format of what they replace.
- Change the words that differ and leave the rest. A whole new text for a paragraph is needed only when most of it is new.
- List the blocks again before you change the new document once more.
- A table of contents goes along by itself. When you add, remove or reword a heading, the program does the same with its entry. Do not set an entry by hand, also when your task asks for one. The program says what it did, or why it left the table alone.

### What to tell the person

Say in your answer which document you changed, where, and the name under which you saved it. Pass on what the program says about the whole document: that the pages in a table of contents are those from before, that Word records changes there, that it is protected or signed. Name each place that it left alone.

## What makes a document good

- Say first what the reader needs most. Details follow.
- A heading says what stands below it. Three levels are enough for most documents.
- With `--title` begin the text itself without a heading that says the same.
- A table holds values that are compared. More than five columns do not fit on a page.
- Write in the language of the person who reads it, and set `--language` to it. In a document that exists, write in its language and in its tone.
- Do not make up a name, a date, a number or a signature. Leave a gap that one sees, such as "[date]", and say in your answer what is missing.

## What the programs cannot do

- Neither makes a table of contents, a footnote or a letterhead.
- Neither counts pages. The pages in a table of contents that is there are those from before the change. Word counts them when a person marks the whole text and presses F9. Say so in your answer.
- Nothing in the sandbox draws the pages of a document, so do not look for such a program. Say in your answer that nobody has seen how the pages look, and that a person should look at them in Word.
- A changed document keeps its columns, its margins and its headers. `replace` changes words in a header or a footnote that exists. A table gets no new column, and a picture is not exchanged.
- What somebody changed while Word recorded it stays alone until a person accepts it. The same holds for comments and for what Word fills in by itself, such as a date.
- What you change is not marked as a recorded change.

When the task needs something else that they cannot do, make every other change with them first. Then write a program of your own with `python-docx` in the part `temp`, and let it work on the document that came out. The library cannot count pages.
