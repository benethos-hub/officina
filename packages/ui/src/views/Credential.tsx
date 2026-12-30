import { useState } from "react";

import type { Project } from "../api/types";
import { Button, Buttons } from "../blocks/Button";
import { Form, Input } from "../blocks/Form";
import { removeCredential, setCredential } from "../live/projects";
import { Removing } from "./Removing";
import { useSending } from "./sending";

/**
 * The ways to set and to remove the credential for the remote.
 *
 * No request returns it, so nobody can read it here.
 */
export function Credential({ project }: { project: Project }) {
  const [entering, setEntering] = useState(false);
  const [removing, setRemoving] = useState(false);
  if (entering) {
    return (
      <Fields
        projectId={project.id}
        done={() => {
          setEntering(false);
        }}
      />
    );
  }
  return (
    <>
      <Buttons>
        <Button
          small
          onClick={() => {
            setEntering(true);
          }}
        >
          {project.has_credential ? "Replace the credential" : "Enter a credential"}
        </Button>
        {project.has_credential && (
          <Button
            small
            aria-expanded={removing}
            onClick={() => {
              setRemoving(!removing);
            }}
          >
            Remove it
          </Button>
        )}
      </Buttons>
      {removing && project.has_credential && (
        <Removing
          small
          question="Remove the credential? The agents reach the remote with it, and nobody can read it here to enter it again."
          button="Remove the credential"
          remove={() => removeCredential(project.id)}
          keep={() => {
            setRemoving(false);
          }}
        />
      )}
    </>
  );
}

function Fields({ projectId, done }: { projectId: string; done: () => void }) {
  const [user, setUser] = useState("");
  const [secret, setSecret] = useState("");
  const { sending, failed, send } = useSending();

  function keep() {
    void send(async () => {
      const name = user.trim();
      await setCredential(projectId, { secret, ...(name !== "" && { user: name }) });
      done();
    });
  }

  return (
    <Form label="Enter the credential" send={keep}>
      <Input
        label="Token or password"
        value={secret}
        change={setSecret}
        type="password"
        autoComplete="new-password"
        required
        minLength={8}
        maxLength={2000}
        hint="Nobody can read it here again. An agent that works with the remote can read it in its copy. Give a token for this one repository and nothing else."
      />
      <Input
        label="Name of the user"
        value={user}
        change={setUser}
        autoComplete="off"
        maxLength={200}
        placeholder="most servers take any name beside a token"
      />
      <Buttons>
        <Button look="main" type="submit" disabled={sending || secret === ""}>
          Keep the credential
        </Button>
        <Button onClick={done}>Cancel</Button>
      </Buttons>
      {failed !== null && <p role="alert">{failed}</p>}
    </Form>
  );
}
