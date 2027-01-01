import { expect, test } from "vitest";

import { whyNot } from "./linkRule";

function whyNoName(name: string, taken: string[] = []) {
  return whyNot({ name, address: "https://docs.example.org/guide", inside: false }, taken);
}

function whyNoAddress(address: string) {
  return whyNot({ name: "docs", address, inside: false }, []);
}

test("a link that the server takes is taken", () => {
  expect(whyNoName("docs", ["wiki"])).toBeNull();
  expect(whyNoName("Wiki_2026")).toBeNull();
  expect(whyNoName("inside.api")).toBeNull();
  expect(whyNoAddress("http://wiki.example:8080/a?b=c#d")).toBeNull();
  expect(whyNoAddress("http://127.0.0.1:9000/")).toBeNull();
  // An at sign in the path is no name.
  expect(whyNoAddress("https://docs.example.org/@team")).toBeNull();
});

test("nothing is said of a field that is still empty", () => {
  expect(whyNoName("")).toBeNull();
  expect(whyNoAddress("")).toBeNull();
  expect(whyNot({ name: "my docs", address: "", inside: false }, [])).toMatch(/is no name/);
});

test("a name that the server refuses is refused with a reason", () => {
  expect(whyNoName("my docs")).toMatch(/^"my docs" is no name of a link/);
  expect(whyNoName("Temp")).toBe(
    '"Temp" is the name of a part of a workplace. A link needs another one.',
  );
  expect(whyNoName("working-copy")).toMatch(/part of a workplace/);
  expect(whyNoName("skills")).toMatch(/part of a workplace/);
  expect(whyNoName(".docs")).toMatch(/is no name of a link/);
  expect(whyNoName("a..b")).toMatch(/is no name of a link/);
  expect(whyNoName("a".repeat(101))).toBe("A name has at most 100 characters.");
  expect(whyNoName("docs", ["wiki", "docs"])).toBe("The project has a link docs already.");
});

test("an address that the server refuses is refused with a reason", () => {
  const begins = /^The address begins with http:\/\/ or https:\/\//;
  for (const wrong of [
    "docs.example.org",
    "ftp://docs.example.org",
    "https://docs.example.org/a b",
    "https://b\u00fccher.example/",
  ]) {
    expect(whyNoAddress(wrong)).toMatch(begins);
  }
  for (const wrong of [
    "https:///guide",
    "https://docs.example.org:0/",
    "https://:8080/guide",
    "https://docs.example.org:port/",
  ]) {
    expect(whyNoAddress(wrong)).toBe("The address names no host.");
  }
  const named = "The address holds a name or a password. A link takes none.";
  expect(whyNoAddress("https://reader@docs.example.org/")).toBe(named);
  // An empty name before the host counts as a name too.
  expect(whyNoAddress("https://@docs.example.org/")).toBe(named);
  expect(whyNoAddress(`https://docs.example.org/${"a".repeat(2000)}`)).toBe(
    "An address has at most 2000 characters.",
  );
});
