import { afterEach, expect, test, vi } from "vitest";

import { RefusedError, post, postBytes } from "./post";

afterEach(() => {
  vi.unstubAllGlobals();
});

function answerWith(status: number, body?: unknown) {
  const asked = vi.fn<(path: string, request?: RequestInit) => Promise<Response>>(() =>
    Promise.resolve(
      new Response(body === undefined ? null : JSON.stringify(body), { status }),
    ),
  );
  vi.stubGlobal("fetch", asked);
  return asked;
}

async function reason(sending: Promise<unknown>): Promise<string> {
  const error: unknown = await sending.catch((thrown: unknown) => thrown);
  if (!(error instanceof RefusedError)) throw new Error("nothing was refused");
  return error.message;
}

test("a change goes as JSON with its method, and without a body it has none", async () => {
  const asked = answerWith(204);
  await post("/api/projects/p", { folders: ["plans"] }, "PATCH");
  await post("/api/threads/t/close");
  expect(asked.mock.calls).toEqual([
    [
      "/api/projects/p",
      {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: '{"folders":["plans"]}',
      },
    ],
    ["/api/threads/t/close", { method: "POST" }],
  ]);
});

test("a file goes as plain bytes", async () => {
  const asked = answerWith(201, {});
  const file = new Blob(["a;b"]);
  await postBytes("/api/projects/p/files/fees.csv", file);
  expect(asked.mock.calls).toEqual([
    [
      "/api/projects/p/files/fees.csv",
      {
        method: "POST",
        headers: { "Content-Type": "application/octet-stream" },
        body: file,
      },
    ],
  ]);
});

test("a refusal says the sentence of the server", async () => {
  answerWith(409, { detail: "The project has files. Their place stays." });
  expect(await reason(post("/api/projects/p", {}, "PATCH"))).toBe(
    "The project has files. Their place stays.",
  );
});

test("a request that the server does not have is said to be too new for it", async () => {
  const older = "The server does not know this request. It can be older than this page.";
  answerWith(404, { detail: "Not Found" });
  expect(await reason(post("/api/projects/p/links", {}))).toBe(older);
  answerWith(405, { detail: "Method Not Allowed" });
  expect(await reason(post("/api/projects/p/links/a", {}, "PUT"))).toBe(older);
  // The server has the request and knows no such project.
  answerWith(404, { detail: "There is no project with this id." });
  expect(await reason(post("/api/projects/p/links", {}))).toBe(
    "There is no project with this id.",
  );
});

test("a refused field is named with what the server says about it", async () => {
  answerWith(422, {
    detail: [
      {
        type: "value_error",
        loc: ["body", "folders"],
        msg: "Value error, a name stands there twice",
      },
      { type: "string_too_long", loc: ["body", "description"], msg: "Too long" },
    ],
  });
  expect(await reason(post("/api/projects/p", {}, "PATCH"))).toBe(
    "The server does not take the field folders: a name stands there twice",
  );

  // In a list the place ends with the number of the entry.
  answerWith(422, {
    detail: [
      {
        loc: ["body", "folders", 1],
        msg: "Value error, a part of a workplace has this name",
      },
    ],
  });
  expect(await reason(post("/api/projects/p", {}, "PATCH"))).toBe(
    "The server does not take the field folders: a part of a workplace has this name",
  );

  // The name of a file stands in the path, not in the body.
  answerWith(422, {
    detail: [{ loc: ["path", "name"], msg: "String should match pattern '^[a-z]+$'" }],
  });
  expect(await reason(postBytes("/api/projects/p/files/a b", new Blob([])))).toBe(
    "The server does not take the field name: String should match pattern '^[a-z]+$'",
  );
});

test("a refusal without words is said in words of the page", async () => {
  answerWith(422, { detail: [] });
  expect(await reason(post("/api/projects"))).toBe(
    "The server does not take one of the fields.",
  );
  answerWith(422, { detail: [{ msg: "Value error, it is odd" }] });
  expect(await reason(post("/api/projects"))).toBe(
    "The server does not take one of the fields: it is odd",
  );
  answerWith(413);
  expect(await reason(postBytes("/api/projects/p/files/a.b", new Blob([])))).toBe(
    "The server takes no file of this size.",
  );
  answerWith(500);
  expect(await reason(post("/api/projects"))).toBe("The server answered 500.");
});

test("a refusal holds its status and how long the server wants to wait", async () => {
  async function refusal(headers: Record<string, string>) {
    vi.stubGlobal("fetch", () =>
      Promise.resolve(new Response(null, { status: 429, headers })),
    );
    const error: unknown = await post("/api/session").catch((thrown: unknown) => thrown);
    return error instanceof RefusedError ? [error.status, error.wait] : error;
  }
  expect(await refusal({ "Retry-After": "60" })).toEqual([429, 60]);
  expect(await refusal({})).toEqual([429, null]);
  expect(await refusal({ "Retry-After": "Thu, 31 Dec 2026 08:00:00 GMT" })).toEqual([429, null]);
});
