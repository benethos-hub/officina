import { Page, Sheet } from "../blocks/Page";
import { PageHead } from "../blocks/PageHead";
import { OVERVIEW } from "./address";

const WAY_BACK = [{ label: "Overview", address: OVERVIEW }];

/** Says that the server knows no such thing, in place of its page. */
export function Unknown({ what }: { what: "project" | "thread" | "run" | "chat" }) {
  return (
    <Page>
      <PageHead steps={WAY_BACK} title={`No such ${what}`} />
      <Sheet slim>
        <p className="alone" role="alert">
          The server knows no {what} with this id.
        </p>
      </Sheet>
    </Page>
  );
}

/** Says that an address leads to no page of this interface. */
export function NoPage() {
  return (
    <Page>
      <PageHead steps={WAY_BACK} title="No such page" />
      <Sheet slim>
        <p className="alone" role="alert">
          There is no page with this address.
        </p>
      </Sheet>
    </Page>
  );
}

/** Says that an error kept a page from being shown. */
export function BrokenPage() {
  return (
    <Page>
      <PageHead steps={WAY_BACK} title="This page could not be shown" />
      <Sheet slim>
        <p className="alone" role="alert">
          An error kept this page from being shown. Load it again, or go to the overview.
        </p>
      </Sheet>
    </Page>
  );
}
