---
name: word-document
description: Makes a Word document (.docx) from a text in Markdown, with headings, lists, tables, pictures and page numbers. Use it when a task asks for a Word file, or for a report, a letter or a handout that a person opens in an office program.
metadata:
  agent-xt-python-packages: python-docx
---

# Make a Word document

The program `scripts/make_document.py` turns a Markdown file into a Word document. Use it for every ordinary document. The last section says what it cannot do.

## The way

1. Write the text as Markdown into a file in the part `temp`, for example `report.md`.
2. Run the program. It takes the Markdown file and the document that it makes. A command begins in your working copy, or in the part `temp` when the project has no repository. These paths are right in both:

   ```
   python ../skills/word-document/scripts/make_document.py ../temp/report.md ../temp/report.docx --title "Takings in November"
   ```

   `--title` puts a title above the text and into the properties of the file. `--language` sets the language for the spelling check, as in `--language de`. Without it that is English.
3. Read what the program prints. It lists the headings with their levels, each table with its rows and columns, and the pictures. A line that begins with `Left as text` names what it did not understand, with the line of the Markdown file. Mend that there and run the program again.
4. Save the document with `save_result` and name it in your answer. It does not belong in the repository, unless the task says so.

## What the Markdown file can hold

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

## What makes a document good

- Say first what the reader needs most. Details follow.
- A heading says what stands below it. Three levels are enough for most documents.
- With `--title` begin the text itself without a heading that says the same.
- A table holds values that are compared. More than five columns do not fit on a page.
- Write in the language of the person who reads it, and set `--language` to it.
- Do not make up a name, a date, a number or a signature. Leave a gap that one sees, such as "[date]", and say in your answer what is missing.

## What the program cannot do

It makes no table of contents, no footnotes and no letterhead, and it changes no document that exists. For one of these write a program of your own with `python-docx` in the part `temp`. The library cannot count pages. A table of contents has to be updated once by the person who opens the document.
