import { useState } from "react";
import type { ReactNode } from "react";

import { HERE, placeOfPasskeys } from "../api/passkey";
import { MAX_FACTORS, addDevice, makeRecoveryCodes, removeFactor } from "../api/secondFactor";
import type { Factor, SecondFactor } from "../api/secondFactor";
import { Button } from "../blocks/Button";
import { Card } from "../blocks/Card";
import { LinkOutside } from "../blocks/Link";
import { Entry, Rows } from "../blocks/Rows";
import { useSecondFactor } from "../live/me";
import { NameOfFactor, NewApp } from "./NewApp";
import { ProofForm } from "./ProofForm";
import { RecoveryCodes } from "./RecoveryCodes";
import { Time } from "./Time";
import "./users.css";

interface Props {
  stand: number;
  changed: () => void;
}

type Open = "device" | "app" | "codes" | null;

const PASSKEY = "A passkey lies on a device that asks for a PIN, a finger or a face. ";

/** The devices and apps that a person shows at the sign-in, and the recovery codes. */
export function OwnSecondFactor({ stand, changed }: Props) {
  const { data } = useSecondFactor(stand);
  const [open, setOpen] = useState<Open>(null);
  const [codes, setCodes] = useState<string[] | null>(null);
  // A server of an earlier version has none.
  if (data === null) return null;
  const { devices = [], apps, possible } = data;
  const takesPasskeys = possible && data.devices !== undefined;
  const close = () => {
    setOpen(null);
  };
  const added = (made: string[] | null) => {
    setCodes(made);
    close();
    changed();
  };
  const isFree = open === null && codes === null;
  const has = devices.length + apps.length > 0;
  const place = placeOfPasskeys();
  return (
    <Card
      title="Second factor"
      tools={
        isFree &&
        possible && (
          <>
            {takesPasskeys && place === HERE && devices.length < MAX_FACTORS && (
              <Opener open={setOpen} part="device">
                Add a passkey
              </Opener>
            )}
            {apps.length < MAX_FACTORS && (
              <Opener open={setOpen} part="app">
                Add an app
              </Opener>
            )}
          </>
        )
      }
    >
      <p className="hint">
        {possible
          ? `With one, a password alone lets nobody in. ${takesPasskeys ? PASSKEY : ""}An app shows codes. Adding or removing one ends your other sessions.`
          : "This server has no key for credentials, so it cannot store a second factor. Whoever runs the server can give it one."}
      </p>
      {takesPasskeys && place !== HERE && <WherePasskeysWork place={place} />}
      {open === "device" && <NewDevice added={added} cancel={close} />}
      {open === "app" && <NewApp added={added} cancel={close} />}
      {codes !== null && (
        <RecoveryCodes
          codes={codes}
          done={() => {
            setCodes(null);
          }}
        />
      )}
      {has && (
        <Rows label="Your second factors">
          {devices.map((one) => (
            <FactorEntry key={one.id} kind="devices" factor={one} changed={changed} />
          ))}
          {apps.map((one) => (
            <FactorEntry key={one.id} kind="apps" factor={one} changed={changed} />
          ))}
        </Rows>
      )}
      {has && open !== "codes" && (
        <CodesLeft factors={data}>
          {isFree && (
            <Opener open={setOpen} part="codes">
              Make new codes
            </Opener>
          )}
        </CodesLeft>
      )}
      {open === "codes" && (
        <ProofForm
          label="Make new recovery codes"
          button="Make new codes"
          cancel={close}
          send={async (proof) => {
            added(await makeRecoveryCodes(proof));
          }}
        >
          <p>You get ten new codes. The old ones hold no longer.</p>
        </ProofForm>
      )}
    </Card>
  );
}

interface OpenerProps {
  part: Open;
  open: (part: Open) => void;
  children: string;
}

function Opener({ part, open, children }: OpenerProps) {
  return (
    <Button
      small
      onClick={() => {
        open(part);
      }}
    >
      {children}
    </Button>
  );
}

function CodesLeft({ factors, children }: { factors: SecondFactor; children: ReactNode }) {
  const left = factors.recovery_codes_left;
  return (
    <p className="factline">
      <span>
        {left === 0 && "No recovery code is left."}
        {left === 1 && "One recovery code is left."}
        {left > 1 && `${String(left)} recovery codes are left.`}
      </span>
      {children}
    </p>
  );
}

/** Says why no passkey can be added here, and where one can. */
function WherePasskeysWork({ place }: { place: string | null }) {
  return (
    <p className="hint">
      {place === null ? (
        "Browsers take a passkey only under a name with HTTPS, or under localhost. This page has neither."
      ) : (
        <>
          Browsers take no passkey under an address in numbers. Open the page as{" "}
          <LinkOutside href={place} title="Opens in a new tab">
            {new URL(place).host}
          </LinkOutside>{" "}
          to add one, and sign in there. You use it there too.
        </>
      )}
    </p>
  );
}

interface NewDeviceProps {
  added: (codes: string[] | null) => void;
  cancel: () => void;
}

function NewDevice({ added, cancel }: NewDeviceProps) {
  const [name, setName] = useState("");
  return (
    <ProofForm
      label="Add a passkey"
      button="Ask the device"
      cancel={cancel}
      send={async (proof) => {
        added(await addDevice(name.trim(), proof));
      }}
    >
      <NameOfFactor name={name} change={setName} placeholder="such as laptop" />
    </ProofForm>
  );
}

interface EntryProps {
  kind: "devices" | "apps";
  factor: Factor;
  changed: () => void;
}

function FactorEntry({ kind, factor, changed }: EntryProps) {
  const [asking, setAsking] = useState(false);
  const { id, name, added, last_used } = factor;
  return (
    <Entry
      title={name}
      about={
        <>
          {kind === "devices" ? "Passkey" : "App with codes"}, added <Time value={added} />
          {last_used === null ? (
            ", not used yet"
          ) : (
            <>
              , last used <Time value={last_used} />
            </>
          )}
        </>
      }
      tools={
        <Button
          small
          aria-label={`Remove ${name}`}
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
        <ProofForm
          label={`Remove ${name}`}
          button="Remove it"
          risk
          cancel={() => {
            setAsking(false);
          }}
          send={async (proof) => {
            await removeFactor(kind, id, proof);
            changed();
          }}
        >
          <p>
            {name} no longer lets you in. With your last one the recovery codes go too, and the
            password alone lets you in.
          </p>
        </ProofForm>
      ) : undefined}
    </Entry>
  );
}
