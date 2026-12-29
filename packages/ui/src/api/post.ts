/** The server did not do what it was asked. The message says why. */
export class RefusedError extends Error {}

/** Ask the server to change something. Throws `RefusedError` when it does not. */
export async function post(
  path: string,
  body?: unknown,
  method: "POST" | "PATCH" | "PUT" | "DELETE" = "POST",
): Promise<Response> {
  const answer = await fetch(path, {
    method,
    ...(body !== undefined && {
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  });
  if (!answer.ok) throw new RefusedError(await reasonOf(answer));
  return answer;
}

/** Hand the server a file as plain bytes. Throws `RefusedError` when it refuses it. */
export async function postBytes(path: string, body: Blob): Promise<Response> {
  const answer = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/octet-stream" },
    body,
  });
  if (!answer.ok) throw new RefusedError(await reasonOf(answer));
  return answer;
}

/** The server gives a sentence, or a list when a field is wrong. */
async function reasonOf(answer: Response): Promise<string> {
  const said = (await answer.json().catch(() => null)) as { detail?: unknown } | null;
  if (typeof said?.detail === "string") return said.detail;
  if (answer.status === 422) return "The server does not take one of the fields.";
  if (answer.status === 413) return "The server takes no file of this size.";
  return `The server answered ${String(answer.status)}.`;
}
