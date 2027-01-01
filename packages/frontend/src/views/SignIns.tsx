import type { SignInEntry } from "../api/users";
import { Chip } from "../blocks/Chip";
import { Link } from "../blocks/Link";
import { LongList, useSoFar } from "../blocks/LongList";
import { None } from "../blocks/Page";
import { Entry, Rows } from "../blocks/Rows";
import { useSignIns } from "../live/users";
import type { Whose } from "../live/users";
import { userAddress } from "./address";
import { Time } from "./Time";

interface Props {
  of: Whose;
  /** Another one after each change of the page. */
  stand?: number;
}

/** The record of what happened to the accounts, the newest first. */
export function SignIns({ of, stand = 0 }: Props) {
  const soFar = useSoFar();
  const { data, unknown } = useSignIns(of, soFar.most, stand);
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
            title={<What entry={entry} named={of === "all"} />}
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
  const { id, name } = entry.user;
  if (name === null) return `A removed user ${words}`;
  return (
    <>
      <Link href={userAddress(id)}>{name}</Link> {words}
    </>
  );
}

/**
 * What each kind of entry says of its user. `about` is a token or a device. What somebody else
 * can do ends so that "by" and a name can follow.
 */
const WORDS: Record<SignInEntry["kind"], string> = {
  signed_in: "signed in",
  refused: "was refused",
  password_changed: "set a new password",
  one_time_password_given: "was given a one-time password",
  factor_added: "added the second factor",
  factor_removed: "removed the second factor",
  factors_taken_away: "was left without a second factor",
  recovery_code_used: "used a recovery code",
  recovery_codes_made: "made new recovery codes",
  token_made: "made the token",
  token_removed: "removed the token",
  user_made: "was made",
  renamed: "was renamed",
  made_administrator: "was made an administrator",
  removed_as_administrator: "was removed as an administrator",
  switched_off: "was switched off",
  switched_on: "was switched on again",
  sessions_ended: "was signed out everywhere",
  tokens_ended: "was left without a token",
  user_removed: "was removed",
};

/** The server can be newer than the page. What it does not know stands there as it is. */
export function sayWhat({ kind, about, by }: SignInEntry): string {
  const known: Partial<Record<string, string>> = WORDS;
  const words = known[kind] ?? kind.replaceAll("_", " ");
  const what = about === null ? words : `${words} ${about}`;
  return by === null ? what : `${what} by ${by.name ?? "a removed user"}`;
}
