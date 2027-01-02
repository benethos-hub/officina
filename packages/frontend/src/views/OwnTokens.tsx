import { useState } from "react";

import { Loading } from "../blocks/Loading";
import { MAX_TOKEN_NAME, makeToken, removeToken } from "../api/me";
import type { Token } from "../api/me";
import { Button, Buttons } from "../blocks/Button";
import { Card } from "../blocks/Card";
import { Input, Select } from "../blocks/Form";
import { Entry, Rows } from "../blocks/Rows";
import { ShownOnce } from "../blocks/ShownOnce";
import { useTokens } from "../live/me";
import { ProofForm } from "./ProofForm";
import { Removing } from "./Removing";
import { Time } from "./Time";

import "./users.css";

interface Props {
  stand: number;
  changed: () => void;
}

/** The tokens with which programs use the API in the name of a person. */
export function OwnTokens({ stand, changed }: Props) {
  const { data, unknown } = useTokens(stand);
  const [making, setMaking] = useState(false);
  const tokens = data?.tokens ?? [];
  return (
    <Card
      title="Tokens for programs"
      tools={
        !making && (
          <Button
            small
            onClick={() => {
              setMaking(true);
            }}
          >
            New token
          </Button>
        )
      }
    >
      <p className="hint">
        A program uses the API with a token and may do there what you may, apart from a few
        things. It reaches neither users nor passwords nor other tokens. It shares nothing,
        hands no project over and does not change the settings for all projects.
      </p>
      {making && (
        <NewToken
          made={changed}
          close={() => {
            setMaking(false);
          }}
        />
      )}
      <Loading unknown={unknown} />
      {tokens.length > 0 && (
        <Rows label="Your tokens">
          {tokens.map((token) => (
            <TokenEntry key={token.id} token={token} changed={changed} />
          ))}
        </Rows>
      )}
      {data !== null && tokens.length === 0 && !making && <p>None yet.</p>}
    </Card>
  );
}

function TokenEntry({ token, changed }: { token: Token; changed: () => void }) {
  const [asking, setAsking] = useState(false);
  return (
    <Entry
      title={token.name}
      about={
        <>
          {isOver(token) ? "Ended" : "Ends"} <Time value={token.ends} />
          {token.last_used === null ? (
            ", not used yet"
          ) : (
            <>
              , last used <Time value={token.last_used} />
            </>
          )}
        </>
      }
      tools={
        <Button
          small
          aria-label={`Remove the token ${token.name}`}
          aria-expanded={asking}
          onClick={() => {
            setAsking(!asking);
          }}
        >
          Remove
        </Button>
      }
    >
      {asking ? (
        <Removing
          question={
            isOver(token)
              ? `Remove the token ${token.name} from the list? It lets nobody in already.`
              : `Remove the token ${token.name}? A program that uses it no longer gets in.`
          }
          button="Remove the token"
          remove={async () => {
            await removeToken(token.id);
            changed();
          }}
          keep={() => {
            setAsking(false);
          }}
        />
      ) : undefined}
    </Entry>
  );
}

/** The list holds a token also after its end. */
function isOver({ ends }: Token): boolean {
  return Date.parse(ends) <= Date.now();
}

const ENDS = [
  ["30", "in 30 days"],
  ["90", "in 90 days"],
  ["365", "in a year"],
] as const;

/** The form for a new token, and after it the token itself. */
function NewToken({ made, close }: { made: () => void; close: () => void }) {
  const [name, setName] = useState("");
  const [days, setDays] = useState("90");
  const [value, setValue] = useState<string | null>(null);
  if (value !== null) {
    return (
      <>
        <p>This is the token {name.trim()}. It is shown this one time.</p>
        <ShownOnce what="the token">{value}</ShownOnce>
        <Buttons>
          <Button look="main" onClick={close}>
            I have it
          </Button>
        </Buttons>
      </>
    );
  }
  return (
    <ProofForm
      label="A new token"
      button="Make the token"
      cancel={close}
      send={async (proof) => {
        setValue(await makeToken(name.trim(), Number(days), proof));
        made();
      }}
    >
      <Input
        label="What it is for"
        value={name}
        change={setName}
        short
        required
        maxLength={MAX_TOKEN_NAME}
        pattern=".*\S.*"
        title="A name with at least one character."
        placeholder="such as editor on the laptop"
        autoComplete="off"
      />
      <Select label="Ends" value={days} change={setDays} choices={[...ENDS]} />
    </ProofForm>
  );
}
