import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { Project, ProjectLink } from "../api/types";
import { App } from "../App";
import { FakeServer, aProject, join, settle, tell } from "../live/fakeServer";

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

const PATH = "/api/projects/parking";
const DOCS = { name: "docs", address: "https://docs.example.org/guide", inside: false };
const WIKI = { name: "wiki", address: "http://wiki.example:8080/", inside: true };

function give(project: Partial<Project>) {
  server.gives.set(PATH, aProject("parking", project));
}

/** Open the page of the links. */
async function open(project: Partial<Project> = {}) {
  give(project);
  server.giveFiles("parking", []);
  window.location.hash = "#/projects/parking/attachments/links";
  render(<App />);
  await join();
}

function page() {
  return within(screen.getByRole("main"));
}

/** The rows of a part, each with its text. */
function rows(part: string) {
  const list = page().queryByRole("list", { name: part });
  if (list === null) return [];
  return within(list)
    .getAllByRole("listitem")
    .map((one) => one.querySelector(".what")?.textContent);
}

async function press(name: string) {
  fireEvent.click(page().getByRole("button", { name }));
  await settle();
}

function fill(label: string, value: string) {
  fireEvent.change(page().getByLabelText(label), { target: { value } });
}

function button(name: string) {
  return page().getByRole<HTMLButtonElement>("button", { name });
}

test("a link shows its address and its mark, and its name opens the page", async () => {
  await open({ links: [DOCS, WIKI] });
  expect(rows("Links")).toEqual([
    "docshttps://docs.example.org/guide",
    "wikihttp://wiki.example:8080/",
  ]);
  expect(page().getAllByText("inside the network")).toHaveLength(1);
  const name = page().getByRole("link", { name: "docs" });
  expect(name.getAttribute("href")).toBe(DOCS.address);
  // The page of somebody else gets a tab of its own and learns nothing of this one.
  expect(name.getAttribute("target")).toBe("_blank");
  expect(name.getAttribute("rel")).toBe("noopener noreferrer");
  expect(page().getByText(/by the name of its link and is not told the address/)).toBeTruthy();
});

test("a link is added by itself", async () => {
  await open({ links: [DOCS] });
  await press("Add a link");
  expect(button("Add the link").disabled).toBe(true);
  // What a link leads to is a page or something else.
  expect(page().getByText(/read the source by this name/)).toBeTruthy();
  // A field that is still empty is no error.
  fill("Name", " wiki ");
  expect(page().queryByRole("alert")).toBeNull();
  expect(button("Add the link").disabled).toBe(true);
  fill("Address", ` ${WIKI.address} `);
  fireEvent.click(page().getByLabelText(/may lead inside the network/));
  await press("Add the link");
  // The other links are not sent, so nothing is undone that somebody else did.
  expect(server.sent).toEqual([{ method: "POST", path: `${PATH}/links`, body: WIKI }]);
  expect(page().queryByRole("form")).toBeNull();
  give({ links: [DOCS, WIKI] });
  await tell({ what: "project", project_id: "parking" });
  expect(rows("Links")).toHaveLength(2);
});

test("a link that the server would refuse is not sent", async () => {
  await open({ links: [DOCS] });
  await press("Add a link");
  fill("Name", "docs");
  expect(page().getByRole("alert").textContent).toBe("The project has a link docs already.");
  fill("Name", "wiki");
  fill("Address", "https://reader:word@docs.example.org/");
  expect(page().getByRole("alert").textContent).toMatch(/holds a name or a password/);
  expect(button("Add the link").disabled).toBe(true);
  fireEvent.submit(page().getByRole("form", { name: "A new link" }));
  await settle();
  expect(server.sent).toEqual([]);
  fill("Address", "https://docs.example.org/");
  expect(page().queryByRole("alert")).toBeNull();
  expect(button("Add the link").disabled).toBe(false);
  await press("Cancel");
  expect(page().queryByRole("form")).toBeNull();
});

test("the form of a link says what the server answers", async () => {
  await open({ links: [] });
  await press("Add a link");
  fill("Name", "docs");
  fill("Address", DOCS.address);
  const refuse = async (status: number, detail: unknown) => {
    server.answers.set(`${PATH}/links`, { status, body: { detail } });
    await press("Add the link");
    return page().getByRole("alert").textContent;
  };
  // Somebody else was faster.
  const taken = "The project has a link docs already.";
  expect(await refuse(409, taken)).toBe(taken);
  const wrong = { loc: ["body", "address"], msg: "Value error, the address names no host" };
  expect(await refuse(422, [wrong])).toBe(
    "The server does not take the field address: the address names no host",
  );
  expect(page().getByRole("form", { name: "A new link" })).toBeTruthy();
});

test("a link is changed by itself and can get another name", async () => {
  await open({ links: [DOCS, WIKI] });
  await press("Change the link docs");
  const form = page().getByRole("form", { name: "Change the link docs" });
  expect(within(form).getByLabelText("Name")).toHaveProperty("value", "docs");
  expect(within(form).getByLabelText("Address")).toHaveProperty("value", DOCS.address);
  // Nothing is changed yet. Its own name is not taken.
  expect(button("Keep the link").disabled).toBe(true);
  expect(page().queryByRole("alert")).toBeNull();
  fireEvent.submit(form);
  await settle();
  expect(server.sent).toEqual([]);
  fill("Name", "wiki");
  expect(page().getByRole("alert").textContent).toBe("The project has a link wiki already.");
  fill("Name", "guide");
  fill("Address", "https://docs.example.org/v2");
  await press("Keep the link");
  const changed: ProjectLink = {
    name: "guide",
    address: "https://docs.example.org/v2",
    inside: false,
  };
  expect(server.sent).toEqual([
    { method: "PUT", path: `${PATH}/links/docs`, body: changed },
  ]);
  expect(page().queryByRole("form")).toBeNull();
});

test("a link is removed after a question", async () => {
  await open({ links: [DOCS, WIKI] });
  await press("Remove the link docs");
  expect(page().getByText(/^Remove the link docs\?.* what it leads to\.$/)).toBeTruthy();
  await press("Keep it");
  expect(server.sent).toEqual([]);
  await press("Remove the link docs");
  await press("Remove the link");
  expect(server.sent).toEqual([
    { method: "DELETE", path: `${PATH}/links/docs`, body: undefined },
  ]);
  give({ links: [WIKI] });
  await tell({ what: "project", project_id: "parking" });
  expect(rows("Links")).toHaveLength(1);
});

test("a project takes no more than 20 links", async () => {
  const many = Array.from({ length: 20 }, (_, at) => ({ ...DOCS, name: `name-${String(at)}` }));
  await open({ links: many });
  expect(page().getByText(/The project has as many links as it can have\.$/)).toBeTruthy();
  expect(page().queryByRole("button", { name: "Add a link" })).toBeNull();
  // With room for one more the button is there again.
  give({ links: many.slice(1) });
  await tell({ what: "project", project_id: "parking" });
  expect(page().queryByText(/as many links as it can have/)).toBeNull();
  expect(page().getByRole("button", { name: "Add a link" })).toBeTruthy();
});

test("a server that does not know the requests yet is named as the reason", async () => {
  await open({ links: [DOCS] });
  const older = "The server does not know this request. It can be older than this page.";
  server.answers.set(`${PATH}/links`, { status: 404, body: { detail: "Not Found" } });
  await press("Add a link");
  fill("Name", "wiki");
  fill("Address", WIKI.address);
  await press("Add the link");
  expect(page().getByRole("alert").textContent).toBe(older);
  await press("Cancel");
  const no = { status: 405, body: { detail: "Method Not Allowed" } };
  server.answers.set(`${PATH}/links/docs`, no);
  await press("Remove the link docs");
  await press("Remove the link");
  expect(page().getByRole("alert").textContent).toBe(older);
});
