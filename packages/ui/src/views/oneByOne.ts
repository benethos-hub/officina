import { RefusedError } from "../api/post";

interface Tried<One> {
  done: One[];
  /** Why the others were not done. */
  refused: string[];
}

/**
 * Do the same with several things, one after the other. One that the server refuses does
 * not stop the rest. When it refuses all of them, that is the error.
 */
export async function oneByOne<One>(
  all: One[],
  request: (one: One) => Promise<void>,
): Promise<Tried<One>> {
  const done: One[] = [];
  const refused: string[] = [];
  for (const one of all) {
    try {
      await request(one);
      done.push(one);
    } catch (error) {
      if (!(error instanceof RefusedError)) throw error;
      refused.push(error.message);
    }
  }
  if (done.length === 0) throw new RefusedError(refused.join(" "));
  return { done, refused };
}
