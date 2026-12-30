import { Page, Sheet } from "../blocks/Page";

/** Says that the server knows no such thing, in place of its page. */
export function Unknown({ what }: { what: "project" | "thread" | "run" | "chat" }) {
  return (
    <Page>
      <Sheet slim>
        <p className="alone" role="alert">
          The server knows no {what} with this id.
        </p>
      </Sheet>
    </Page>
  );
}
