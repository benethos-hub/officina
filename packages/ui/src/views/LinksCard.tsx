import { useState } from "react";

import type { Project, ProjectLink } from "../api/types";
import { Button, Buttons } from "../blocks/Button";
import { Card } from "../blocks/Card";
import { Chip } from "../blocks/Chip";
import { Check, Form, Group, Input } from "../blocks/Form";
import { changeProject } from "../live/projects";
import { MAX_LINKS, whyNot } from "./linkRule";
import { useSending } from "./sending";
import "./files.css";

/** The pages that the agents of the project may read, each under a name. */
export function LinksCard({ project }: { project: Project }) {
  const [changing, setChanging] = useState(false);
  // A server of an earlier version knows no links. It gets no card for them.
  if (project.links === undefined) return null;
  const links = project.links;
  return (
    <Card
      title="Links"
      tools={
        !changing && (
          <Button
            small
            onClick={() => {
              setChanging(true);
            }}
          >
            Change
          </Button>
        )
      }
    >
      {changing ? (
        <Fields
          project={project}
          links={links}
          done={() => {
            setChanging(false);
          }}
        />
      ) : (
        <>
          {links.length === 0 ? (
            <p>None. The agents read no page that the project names.</p>
          ) : (
            <ul className="links" aria-label="Links of the project">
              {links.map((link) => (
                <li key={link.name}>
                  <code className="branch">{link.name}</code>
                  <span className="address">{link.address}</span>
                  {link.inside && <Chip look="idle">inside the network</Chip>}
                </li>
              ))}
            </ul>
          )}
          <p className="hint">
            A link is a page that the agents of the project may read, such as
            documentation. An agent reads it by its name and is not told the address. The
            coordinator knows the address. It adds or removes a link when you ask for it.
          </p>
        </>
      )}
    </Card>
  );
}

/** A link in the form, with a key that stays while its fields change. */
interface Row extends ProjectLink {
  key: number;
}

interface FieldsProps {
  project: Project;
  links: ProjectLink[];
  done: () => void;
}

function Fields({ project, links, done }: FieldsProps) {
  const [rows, setRows] = useState<Row[]>(() =>
    links.map((link, key) => ({ ...link, key })),
  );
  const [next, setNext] = useState(links.length);
  const { sending, failed, send } = useSending();
  // A row that a person left empty is no link.
  const kept = rows
    .map(({ name, address, inside }) => ({
      name: name.trim(),
      address: address.trim(),
      inside,
    }))
    .filter((one) => one.name !== "" || one.address !== "");
  const wrong = whyNot(kept);

  function change(key: number, part: Partial<ProjectLink>) {
    setRows(rows.map((row) => (row.key === key ? { ...row, ...part } : row)));
  }

  function add() {
    setRows([...rows, { key: next, name: "", address: "", inside: false }]);
    setNext(next + 1);
  }

  function keep() {
    // The Enter key sends a form whose button is switched off.
    if (wrong !== null) return;
    void send(async () => {
      await changeProject(project.id, { links: kept });
      done();
    });
  }

  return (
    <Form label="Change the links" send={keep}>
      {rows.map((row, at) => (
        <Group
          key={row.key}
          label={`Link ${String(at + 1)}`}
          tools={
            <Button
              small
              onClick={() => {
                setRows(rows.filter((one) => one.key !== row.key));
              }}
            >
              Remove
            </Button>
          }
        >
          <Input
            label="Name"
            value={row.name}
            change={(name) => {
              change(row.key, { name });
            }}
            short
            maxLength={100}
            placeholder="docs"
            // The fields of a new link stand above the button that added it.
            autoFocus={row.key >= links.length}
          />
          <Input
            label="Address"
            value={row.address}
            change={(address) => {
              change(row.key, { address });
            }}
            maxLength={2000}
            placeholder="https://"
          />
          <Check
            label="The address may lead inside the network of the worker"
            hint="With this mark the worker asks addresses inside its own network, on its own machine too."
            checked={row.inside}
            change={(inside) => {
              change(row.key, { inside });
            }}
          />
        </Group>
      ))}
      {rows.length === 0 && <p className="hint">The project names no link.</p>}
      <Buttons>
        <Button disabled={rows.length >= MAX_LINKS} onClick={add}>
          Add a link
        </Button>
      </Buttons>
      {wrong !== null && <p role="alert">{wrong}</p>}
      <Buttons>
        <Button look="main" type="submit" disabled={sending || wrong !== null}>
          Keep the links
        </Button>
        <Button onClick={done}>Cancel</Button>
      </Buttons>
      {failed !== null && <p role="alert">{failed}</p>}
    </Form>
  );
}
