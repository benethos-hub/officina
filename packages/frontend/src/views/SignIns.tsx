import type { SignInEntry } from "../api/users";
import { Chip } from "../blocks/Chip";
import { Link } from "../blocks/Link";
import { LongList, useSoFar } from "../blocks/LongList";
import { None } from "../blocks/Page";
import { Entry, Rows } from "../blocks/Rows";
import { useSignIns } from "../live/users";
import { userAddress } from "./address";
import { Time } from "./Time";

interface Props {
  /** The user whose part it is. Left out, it is the whole record. */
  userId?: string;
  /** Another one after each change of the page. */
  stand?: number;
}

/** The record of what happened to the accounts, the newest first. */
export function SignIns({ userId, stand = 0 }: Props) {
  const soFar = useSoFar();
  const { data, unknown } = useSignIns(userId, soFar.most, stand);
  const entries = data?.entries ?? [];
  if (entries.length === 0) {
    return <None>{sayNone(data !== null, unknown)}</None>;
  }
  return (
    <LongList soFar={soFar} shown={entries.length} of={data?.total ?? entries.length}>
      <Rows label="Record of the sign-ins">
        {entries.map((entry) => (
          <Entry
            key={entry.number}
            title={<What entry={entry} named={userId === undefined} />}
            about={`from ${entry.address}`}
            when={
              <>
                {entry.kind === "refused" && <Chip look="bad">refused</Chip>}{" "}
                <Time value={entry.time} />
              </>
            }
          />
        ))}
      </Rows>
    </LongList>
  );
}

function sayNone(loaded: boolean, unknown: boolean): string {
  if (unknown) return "The server is older than this page. It keeps no record yet.";
  return loaded ? "Nothing happened yet." : "The record is loading.";
}

/** What happened, behind the name of the user when the list holds several. */
function What({ entry, named }: { entry: SignInEntry; named: boolean }) {
  const words = sayWhat(entry);
  if (!named) return words.charAt(0).toUpperCase() + words.slice(1);
  if (entry.user === null) return `A name that nobody has ${words}`;
  return (
    <>
      <Link href={userAddress(entry.user.id)}>{entry.user.name}</Link> {words}
    </>
  );
}

/** What each kind of entry says of its user. `about` is a token or a device. */
const WORDS: Partial<Record<string, string>> = {
  signed_in: "signed in",
  refused: "was refused",
  password_changed: "set a new password",
  one_time_password_given: "got a one-time password",
  factor_added: "added the second factor",
  factor_removed: "removed the second factor",
  factors_taken_away: "lost every second factor",
  recovery_code_used: "used a recovery code",
  recovery_codes_made: "made new recovery codes",
  token_made: "made the token",
  token_removed: "removed the token",
  user_made: "was made",
  user_changed: "was changed",
  user_removed: "was removed",
};

/** The server can be newer than the page. What it does not know stands there as it is. */
export function sayWhat({ kind, about, by }: SignInEntry): string {
  const words = WORDS[kind] ?? kind.replaceAll("_", " ");
  const what = about === null ? words : `${words} ${about}`;
  return by === null ? what : `${what} by ${by.name}`;
}
