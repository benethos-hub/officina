import { useState } from "react";

import type { ProjectLink } from "../api/types";
import { Button, Buttons } from "../blocks/Button";
import { Check, Form, Input } from "../blocks/Form";
import { addLink, changeLink } from "../live/foldersAndLinks";
import { MAX_ADDRESS, MAX_NAME, whyNot } from "./linkRule";
import { useSending } from "./sending";

interface Props {
  projectId: string;
  /** The link to change. Without one a new link is added. */
  link?: ProjectLink;
  /** The names of the other links. */
  taken: string[];
  /** Close the form. */
  close: () => void;
}

/** The form that adds a link to a project or changes one. */
export function LinkForm({ projectId, link, taken, close }: Props) {
  const isNew = link === undefined;
  const [fields, setFields] = useState(link ?? { name: "", address: "", inside: false });
  const { sending, failed, send } = useSending();
  const written = { ...fields, name: fields.name.trim(), address: fields.address.trim() };
  const wrong = whyNot(written, taken);
  const isWhole = written.name !== "" && written.address !== "";
  const canKeep = isWhole && wrong === null && !isSame(written, link);

  function keep() {
    // The Enter key sends a form whose button is switched off.
    if (!canKeep) return;
    void send(async () => {
      await (isNew ? addLink(projectId, written) : changeLink(projectId, link.name, written));
      close();
    });
  }

  return (
    <Form label={isNew ? "A new link" : `Change the link ${link.name}`} send={keep}>
      <Input
        label="Name"
        value={fields.name}
        change={(name) => {
          setFields({ ...fields, name });
        }}
        short
        maxLength={MAX_NAME}
        placeholder="docs"
        hint="One word. The agents read the source by this name."
      />
      <Input
        label="Address"
        value={fields.address}
        change={(address) => {
          setFields({ ...fields, address });
        }}
        maxLength={MAX_ADDRESS}
        placeholder="https://"
      />
      <Check
        label="The address may lead inside the network of the worker"
        hint="With this mark the worker asks addresses inside its own network, on its own machine too."
        checked={fields.inside}
        change={(inside) => {
          setFields({ ...fields, inside });
        }}
      />
      {wrong !== null && <p role="alert">{wrong}</p>}
      <Buttons>
        <Button look="main" small={!isNew} type="submit" disabled={sending || !canKeep}>
          {isNew ? "Add the link" : "Keep the link"}
        </Button>
        <Button small={!isNew} onClick={close}>
          Cancel
        </Button>
      </Buttons>
      {failed !== null && <p role="alert">{failed}</p>}
    </Form>
  );
}

function isSame(one: ProjectLink, other: ProjectLink | undefined): boolean {
  return (
    one.name === other?.name && one.address === other.address && one.inside === other.inside
  );
}
