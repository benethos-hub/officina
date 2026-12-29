/** Ask the server to change something. Throws when it does not. */
export async function post(path: string, body?: unknown): Promise<Response> {
  const answer = await fetch(path, {
    method: "POST",
    ...(body !== undefined && {
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  });
  if (!answer.ok) throw new Error(`The server answered ${String(answer.status)}.`);
  return answer;
}
