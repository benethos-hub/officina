import { useState } from "react";

import type { NamedUser } from "../api/types";
import { Ask } from "../blocks/Ask";
import { Button, Buttons } from "../blocks/Button";
import { Card } from "../blocks/Card";
import { Form, Select } from "../blocks/Form";
import { Loading } from "../blocks/Loading";
import { Entry, Rows } from "../blocks/Rows";
import { endAccess, giveAccess, useMembers } from "../live/members";
import type { Access, Member } from "../live/members";
import { useUser } from "../live/session";
import { useActiveUsers } from "../live/users";
import { showHidden } from "./hidden";
import { usePersons } from "./persons";
import { Removing } from "./Removing";
import { useSending } from "./sending";
import { Time } from "./Time";

const TITLE = "Who has access";
/** For an access that is not among the levels of the card. */
const WORDS: Record<Access, string> = { read: "Reading", write: "Writing" };

/** An access that the owner can choose, with its name and what it means. */
export interface Level {
  access: Access;
  label: string;
  says: string;
}

export interface SharingProps {
  /** The address of the thing in the API, as `/api/chats/<id>`. */
  at: string;
  /** The word for it in the sentences of the card. */
  thing: "chat" | "project";
  owner: NamedUser;
  /** What can be chosen. The first one is picked at the start. */
  levels: readonly [Level, ...Level[]];
  /** The one who reads the page may share it and end an access. */
  mayChange: boolean;
  /** Given, the card is a question that a person opened and puts away again. */
  putAway?: () => void;
}

/** Who has access to a chat or a project. Its owner changes that here. */
export function SharingCard(props: SharingProps) {
  const { at, putAway } = props;
  // Another thing begins anew, with nothing picked and nothing open.
  const sharing = <Sharing key={at} {...props} />;
  if (putAway === undefined) return <Card title={TITLE}>{sharing}</Card>;
  return (
    <Ask label={TITLE} putAway={putAway}>
      <h3>{TITLE}</h3>
      {sharing}
      <Buttons>
        <Button onClick={putAway}>Close</Button>
      </Buttons>
    </Ask>
  );
}

function Sharing(props: SharingProps) {
  const { at, thing, owner, mayChange } = props;
  const [stand, setStand] = useState(0);
  const { data, unknown } = useMembers(at, stand);
  const { first } = usePersons();
  const own = useUser().id === owner.id;
  const members = data?.members ?? null;
  const changed = () => {
    setStand((before) => before + 1);
  };
  return (
    <>
      <p>{own ? `You own this ${thing}.` : `${first(owner)} owns this ${thing}.`}</p>
      {!mayChange && !own && <p className="hint">Only the owner changes who has access.</p>}
      <Loading unknown={unknown}>{members === null && "The list is loading."}</Loading>
      {members?.length === 0 && <p>Nobody else has access.</p>}
      {members !== null && members.length > 0 && (
        <Rows label="Users with access">
          {members.map((member) => (
            <MemberEntry key={member.user.id} {...props} member={member} changed={changed} />
          ))}
        </Rows>
      )}
      {mayChange && members !== null && (
        <Share {...props} members={members} changed={changed} />
      )}
    </>
  );
}

/** Send a change and load the list again, also after a refusal: it can be out of date. */
async function andLoadAgain(changed: () => void, request: () => Promise<void>) {
  try {
    await request();
  } finally {
    changed();
  }
}

type EntryProps = SharingProps & { member: Member; changed: () => void };

function MemberEntry({ at, thing, levels, mayChange, member, changed }: EntryProps) {
  const [asking, setAsking] = useState<"change" | "end" | null>(null);
  const { first } = usePersons();
  const name = first(member.user);
  const level = levels.find((one) => one.access === member.access);
  const others = levels.filter((one) => one.access !== member.access);
  const close = () => {
    setAsking(null);
  };

  return (
    <Entry
      title={name}
      about={
        <>
          {level?.label ?? WORDS[member.access]}, since <Time value={member.shared_at} />
        </>
      }
      tools={
        mayChange ? (
          <>
            {others.length > 0 && (
              <Button
                small
                aria-label={`Change the access of ${name}`}
                aria-expanded={asking === "change"}
                onClick={() => {
                  setAsking("change");
                }}
              >
                Change
              </Button>
            )}
            <Button
              small
              aria-label={`End the access of ${name}`}
              aria-expanded={asking === "end"}
              onClick={() => {
                setAsking("end");
              }}
            >
              End access
            </Button>
          </>
        ) : undefined
      }
    >
      {mayChange && asking === "change" ? (
        <ChangeAccess
          label={`Change the access of ${name}`}
          levels={others}
          change={(access) =>
            andLoadAgain(changed, () => giveAccess(at, member.user.id, access))
          }
          close={close}
        />
      ) : mayChange && asking === "end" ? (
        <Removing
          question={`End the access of ${name}? ${name} can then no longer open this ${thing}. What was read or downloaded stays with that user.`}
          button="End the access"
          small
          remove={() => andLoadAgain(changed, () => endAccess(at, member.user.id))}
          keep={close}
        />
      ) : undefined}
    </Entry>
  );
}

interface ChangeProps {
  label: string;
  /** The levels other than the one that the user has. */
  levels: readonly Level[];
  change: (access: Access) => Promise<void>;
  close: () => void;
}

function ChangeAccess({ label, levels, change, close }: ChangeProps) {
  const [picked, setPicked] = useState(levels[0]?.access ?? "read");
  const { sending, failed, send } = useSending();

  function keep() {
    void send(async () => {
      await change(picked);
      close();
    });
  }

  return (
    <Form label={label} send={keep}>
      <LevelChoice levels={levels} picked={picked} pick={setPicked} />
      <Buttons>
        <Button look="main" type="submit" disabled={sending}>
          Change the access
        </Button>
        <Button onClick={close}>Cancel</Button>
      </Buttons>
      {failed !== null && <p role="alert">{failed}</p>}
    </Form>
  );
}

interface ChoiceProps {
  levels: readonly Level[];
  picked: Access;
  pick: (access: Access) => void;
}

/** The choice of a level, with what the picked one means. One level is only said. */
function LevelChoice({ levels, picked, pick }: ChoiceProps) {
  const level = levels.find((one) => one.access === picked);
  if (levels.length === 1) return <p>{level?.says}</p>;
  return (
    <Select
      label="Access"
      value={picked}
      change={(value) => {
        const chosen = levels.find((one) => one.access === value);
        if (chosen !== undefined) pick(chosen.access);
      }}
      choices={levels.map(({ access, label }) => [access, label] as const)}
      hint={level?.says}
    />
  );
}

type ShareProps = SharingProps & { members: Member[]; changed: () => void };

/** The form that shares the thing with one more user. */
function Share({ at, thing, owner, levels, members, changed }: ShareProps) {
  const { data, unknown } = useActiveUsers();
  const [user, setUser] = useState("");
  const [access, setAccess] = useState(levels[0].access);
  const { sending, failed, send } = useSending();
  const taken = new Set([owner.id, ...members.map((member) => member.user.id)]);
  const others = (data?.users ?? []).filter((one) => !taken.has(one.id));
  // Who was picked can have got an access since.
  const picked = others.some((one) => one.id === user) ? user : "";
  const nobody =
    data === null && !unknown
      ? "The users are loading."
      : data !== null && others.length === 0
        ? "There is no other user"
        : "Pick a user";

  function share() {
    void send(async () => {
      await andLoadAgain(changed, () => giveAccess(at, picked, access));
      setUser("");
    });
  }

  return (
    <Form label={`Share the ${thing}`} send={share} alwaysThere>
      <Select
        label="User"
        value={picked}
        change={setUser}
        required
        choices={[
          ["", nobody] as const,
          ...others.map(({ id, name }) => [id, showHidden(name)] as const),
        ]}
      />
      <Loading unknown={unknown} />
      <LevelChoice levels={levels} picked={access} pick={setAccess} />
      <Buttons>
        <Button look="main" type="submit" disabled={sending || picked === ""}>
          Share
        </Button>
      </Buttons>
      {failed !== null && <p role="alert">{failed}</p>}
    </Form>
  );
}
