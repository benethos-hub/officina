import { ask } from "./ask";

/** The server did not do what it was asked. The message says why. */
export class RefusedError extends Error {
  readonly status: number;
  /** After how many seconds the server takes such a request again, or null. */
  readonly wait: number | null;

  constructor(message: string, status = 0, wait: number | null = null) {
    super(message);
    this.status = status;
    this.wait = wait;
  }
}

/** Ask the server to change something. Throws `RefusedError` when it does not. */
export async function post(
  path: string,
  body?: unknown,
  method: "POST" | "PATCH" | "PUT" | "DELETE" = "POST",
): Promise<Response> {
  const answer = await ask(path, {
    method,
    ...(body !== undefined && {
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  });
  if (!answer.ok) throw await refusalOf(answer);
  return answer;
}

/** Hand the server a file as plain bytes. Throws `RefusedError` when it refuses it. */
export async function postBytes(path: string, body: Blob): Promise<Response> {
  const answer = await ask(path, {
    method: "POST",
    headers: { "Content-Type": "application/octet-stream" },
    body,
  });
  if (!answer.ok) throw await refusalOf(answer);
  return answer;
}

async function refusalOf(answer: Response): Promise<RefusedError> {
  const wait = Number(answer.headers.get("Retry-After") ?? "none");
  return new RefusedError(
    await reasonOf(answer),
    answer.status,
    Number.isInteger(wait) && wait > 0 ? wait : null,
  );
}

/** What a server says to a path or a method that it does not have. Its own words are others. */
const NO_SUCH_REQUEST = ["Not Found", "Method Not Allowed"];

/** The server gives a sentence, or a list when a field is wrong. */
async function reasonOf(answer: Response): Promise<string> {
  const said = (await answer.json().catch(() => null)) as { detail?: unknown } | null;
  if (typeof said?.detail === "string") {
    return NO_SUCH_REQUEST.includes(said.detail)
      ? "The server does not know this request. It can be older than this page."
      : said.detail;
  }
  if (answer.status === 422) return wrongField(said?.detail);
  if (answer.status === 413) return "The server takes no file of this size.";
  return `The server answered ${String(answer.status)}.`;
}

/** Name the first field that the server refused, with what it says about it. */
function wrongField(detail: unknown): string {
  const [first] = Array.isArray(detail) ? (detail as unknown[]) : [];
  const { loc, msg } = (first ?? {}) as { loc?: unknown; msg?: unknown };
  if (typeof msg !== "string" || msg === "") {
    return "The server does not take one of the fields.";
  }
  // The place leads through the body and, in a list, ends with a number.
  const names = Array.isArray(loc) ? (loc as unknown[]) : [];
  const field = names.findLast((one) => typeof one === "string" && one !== "body");
  // A rule of this system says its reason behind these words.
  const reason = msg.replace(/^Value error, /, "");
  return typeof field === "string"
    ? `The server does not take the field ${field}: ${reason}`
    : `The server does not take one of the fields: ${reason}`;
}
