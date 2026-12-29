import { expect, test } from "vitest";

import type { ProjectLink } from "../api/types";
import { MAX_LINKS, whyNot } from "./linkRule";

function link(name: string, address = "https://docs.example.org/guide"): ProjectLink {
  return { name, address, inside: false };
}

test("links that the server takes are taken", () => {
  expect(whyNot([])).toBeNull();
  expect(
    whyNot([
      link("docs"),
      link("Wiki_2026", "http://wiki.example:8080/a?b=c#d"),
      { name: "inside.api", address: "http://127.0.0.1:9000/", inside: true },
    ]),
  ).toBeNull();
  const many = Array.from({ length: MAX_LINKS }, (_, at) => link(`link-${String(at)}`));
  expect(whyNot(many)).toBeNull();
  expect(whyNot([...many, link("one-more")])).toBe("A project names at most 20 links.");
});

test("a name that the server refuses is refused with a reason", () => {
  expect(whyNot([link("")])).toBe("Each link needs a name.");
  expect(whyNot([link("my docs")])).toMatch(/^"my docs" is no name of a link/);
  expect(whyNot([link(".docs")])).toMatch(/is no name of a link/);
  expect(whyNot([link("a..b")])).toMatch(/is no name of a link/);
  expect(whyNot([link("a".repeat(101))])).toBe("A name has at most 100 characters.");
  expect(whyNot([link("docs"), link("wiki"), link("docs")])).toBe(
    "Two links have the same name.",
  );
});

test("an address that the server refuses is refused with a reason", () => {
  expect(whyNot([link("docs", "")])).toBe("The link docs needs an address.");
  expect(whyNot([link("docs", "docs.example.org")])).toMatch(
    /^The address of docs begins with http:\/\/ or https:\/\//,
  );
  expect(whyNot([link("docs", "ftp://docs.example.org")])).toMatch(/begins with http/);
  expect(whyNot([link("docs", "https://docs.example.org/a b")])).toMatch(/no space/);
  expect(whyNot([link("docs", "https://b\u00fccher.example/")])).toMatch(/no letter/);
  expect(whyNot([link("docs", "https:///guide")])).toBe(
    "The address of docs names no host.",
  );
  expect(whyNot([link("docs", "https://docs.example.org:0/")])).toBe(
    "The address of docs names no host.",
  );
  expect(whyNot([link("docs", "https://:8080/guide")])).toBe(
    "The address of docs names no host.",
  );
  expect(whyNot([link("docs", "https://docs.example.org:port/")])).toBe(
    "The address of docs names no host.",
  );
  // An empty name before the host counts as a name too.
  expect(whyNot([link("docs", "https://@docs.example.org/")])).toMatch(
    /holds a name or a password/,
  );
  // An at sign in the path is no name.
  expect(whyNot([link("docs", "https://docs.example.org/@team")])).toBeNull();
  expect(whyNot([link("docs", "https://reader@docs.example.org/")])).toBe(
    "The address of docs holds a name or a password. A link takes none.",
  );
  expect(whyNot([link("docs", `https://docs.example.org/${"a".repeat(2000)}`)])).toBe(
    "The address of docs has more than 2000 characters.",
  );
});
