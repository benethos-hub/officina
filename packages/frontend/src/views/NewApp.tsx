import { useState } from "react";

import { MAX_FACTOR_NAME, addApp, beginApp } from "../api/secondFactor";
import type { AppSecret } from "../api/secondFactor";
import { Button, Buttons } from "../blocks/Button";
import { Form, Input } from "../blocks/Form";
import { ShownOnce } from "../blocks/ShownOnce";
import { ProofForm } from "./ProofForm";
import { useSending } from "./sending";
import "./users.css";

interface Props {
  /** It is added. The codes are null unless it is the first device or app. */
  added: (codes: string[] | null) => void;
  cancel: () => void;
}

/** Adds an app that shows codes: first the proof, then the secret and the first code. */
export function NewApp({ added, cancel }: Props) {
  const [given, setGiven] = useState<AppSecret | null>(null);
  if (given !== null) return <FirstCode given={given} added={added} cancel={cancel} />;
  return (
    <ProofForm
      label="Add an app"
      button="Go on"
      cancel={cancel}
      send={async (proof) => {
        setGiven(await beginApp(proof));
      }}
    >
      <p>An app on your phone shows a new code every half a minute. It needs no network.</p>
    </ProofForm>
  );
}

function FirstCode({ given, added, cancel }: Props & { given: AppSecret }) {
  const [name, setName] = useState("");
  const [code, setCode] = useState("");
  const { sending, failed, send } = useSending();
  return (
    <Form
      label="Confirm the app"
      send={() => {
        void send(async () => {
          added(await addApp(name.trim(), code.replace(/\s/g, "")));
        });
      }}
    >
      <p>
        Scan the picture with the app, or type the text below it there. Both are shown this one
        time. Then write the code that the app shows, within 15 minutes.
      </p>
      <img className="secret" src={given.picture} alt="The secret for the app, to scan" />
      <ShownOnce what="the secret">{given.secret}</ShownOnce>
      <NameOfFactor name={name} change={setName} placeholder="such as phone" />
      <Input
        label="Code from the app"
        value={code}
        change={setCode}
        short
        required
        inputMode="numeric"
        autoComplete="one-time-code"
        pattern="\s*(\d\s*){6}"
        title="Six digits."
        maxLength={10}
      />
      {failed !== null && <p role="alert">{failed}</p>}
      <Buttons>
        <Button look="main" type="submit" disabled={sending}>
          Add the app
        </Button>
        <Button onClick={cancel}>Cancel</Button>
      </Buttons>
    </Form>
  );
}

interface NameProps {
  name: string;
  change: (name: string) => void;
  placeholder: string;
}

/** The name that a person gives a device or an app, to tell it from the others. */
export function NameOfFactor({ name, change, placeholder }: NameProps) {
  return (
    <Input
      label="Name"
      value={name}
      change={change}
      short
      required
      maxLength={MAX_FACTOR_NAME}
      pattern=".*\S.*"
      title="A name with at least one character."
      placeholder={placeholder}
      autoComplete="off"
    />
  );
}
