import { expect, test } from "vitest";

import { MAX_NAME, endingOf, fittingName, whyNot } from "./fileName";

test("a name of one word with an ending is taken", () => {
  for (const name of ["fees.csv", "Fees_2026-12.tar.gz", "a.b", "9.txt"]) {
    expect(whyNot(name)).toBeNull();
  }
});

test("a name that the server refuses is refused with a reason", () => {
  expect(whyNot("")).toBe("The file needs a name.");
  expect(whyNot("my fees.csv")).toMatch(/one word with an ending/);
  expect(whyNot("fees")).toMatch(/one word with an ending/);
  expect(whyNot("geb\u00fchren.csv")).toMatch(/one word with an ending/);
  expect(whyNot("_fees.csv")).toMatch(/one word with an ending/);
  expect(whyNot("fees..csv")).toMatch(/one word with an ending/);
  expect(whyNot("NUL.txt")).toBe("Windows keeps this name for a device.");
  expect(whyNot("com1.tar.gz")).toBe("Windows keeps this name for a device.");
  expect(whyNot(`${"a".repeat(MAX_NAME)}.csv`)).toBe(
    "A name has at most 100 characters.",
  );
  expect(whyNot(`${"a".repeat(MAX_NAME - 4)}.csv`)).toBeNull();
});

test("a fitting name is offered for a name with spaces and marks", () => {
  expect(fittingName("my fees.csv")).toBe("my-fees.csv");
  expect(fittingName("  Geb\u00fchren M\u00e4rz (2).CSV ")).toBe(
    "Gebuehren-Maerz-2.CSV",
  );
  expect(fittingName("r\u00e9sum\u00e9 \u00e0 jour.pdf")).toBe(
    "resume-a-jour.pdf",
  );
  expect(fittingName("Stra\u00dfe.txt")).toBe("Strasse.txt");
  expect(fittingName("fees.csv")).toBe("fees.csv");
  expect(fittingName("_draft_.final..txt")).toBe("draft_.final.txt");
  expect(fittingName("a/b\\c:d.txt")).toBe("a-b-c-d.txt");
  expect(fittingName("nul.txt")).toBe("file-nul.txt");
  expect(fittingName("---.txt")).toBe("file.txt");
  expect(fittingName(".hidden file.txt")).toBe("hidden-file.txt");
  expect(fittingName("notes.")).toBe("notes");
});

test("every name that is offered with an ending is one the server takes", () => {
  const given = [
    "my fees.csv",
    "  .hidden file.txt",
    "---.txt",
    "con.txt",
    `${"long name ".repeat(20)}.tar.gz`,
    "\u65e5\u672c\u8a9e report.pdf",
  ];
  for (const name of given) expect(whyNot(fittingName(name))).toBeNull();
  expect(fittingName(`${"x".repeat(150)}.csv`)).toHaveLength(MAX_NAME);
});

test("a name without an ending stays without one", () => {
  expect(fittingName("my notes")).toBe("my-notes");
  expect(whyNot(fittingName("my notes"))).toMatch(/one word with an ending/);
  expect(fittingName("???")).toBe("");
});

test("the ending of a name is its last one, in small letters", () => {
  expect(endingOf("Fees 2026.CSV")).toBe("csv");
  expect(endingOf("fees.tar.gz")).toBe("gz");
  expect(endingOf("notes")).toBe("");
});
