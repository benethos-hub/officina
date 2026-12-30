import { Page, Section, Sheet } from "../blocks/Page";
import { SignIns } from "./SignIns";
import { ForAdministrators, UsersHead } from "./UsersHead";

/** The whole record of the sign-ins. */
export function SignInsView() {
  return (
    <ForAdministrators>
      <Page>
        <UsersHead open="sign-ins" />
        <Sheet slim>
          <Section title="Sign-ins" bare>
            <p className="hint onpage">An entry is removed after 90 days.</p>
            <SignIns of="all" />
          </Section>
        </Sheet>
      </Page>
    </ForAdministrators>
  );
}
