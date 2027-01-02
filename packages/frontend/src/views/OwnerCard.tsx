import { useState } from "react";

import type { NamedUser, Project } from "../api/types";
import { Button, Buttons } from "../blocks/Button";
import { Card } from "../blocks/Card";
import { Form } from "../blocks/Form";
import { handProjectOver } from "../live/projects";
import { useMay } from "./access";
import { NextOwner } from "./NextOwner";
import { usePersons } from "./persons";
import { useSending } from "./sending";

/** Who owns the project. The owner can give it to another user here. */
export function OwnerCard({ project }: { project: Project }) {
  const { first } = usePersons();
  const mayOwn = useMay("own");
  const [giving, setGiving] = useState(false);
  const { owner } = project;
  if (!mayOwn) {
    return (
      <Card title="Owner">
        <p>
          {first(owner)} owns this project. Nobody else can hand it over to another user.
        </p>
      </Card>
    );
  }
  return (
    <Card title="Owner">
      <p>You own this project.</p>
      {giving ? (
        <HandOver
          project={project}
          owner={owner}
          close={() => {
            setGiving(false);
          }}
        />
      ) : (
        <Buttons>
          <Button
            onClick={() => {
              setGiving(true);
            }}
          >
            Hand over
          </Button>
        </Buttons>
      )}
    </Card>
  );
}

interface HandOverProps {
  project: Project;
  owner: NamedUser;
  close: () => void;
}

function HandOver({ project, owner, close }: HandOverProps) {
  const [next, setNext] = useState("");
  const { sending, failed, send } = useSending();

  function give() {
    void send(async () => {
      await handProjectOver(project.id, next);
      close();
    });
  }

  return (
    <Form label="Hand the project over" send={give}>
      <NextOwner label="New owner" before={owner.id} picked={next} pick={setNext} />
      <p>
        You keep writing access, until the new owner ends it. You can then set the agents to
        work, and you change no setting. Only the new owner can give the project back to you.
      </p>
      {project.remote !== null && (
        <p>
          The credential for the Git server is removed. If the repository is private, the next
          run fails until somebody enters a new one.
        </p>
      )}
      <Buttons>
        <Button look="risk" type="submit" disabled={sending}>
          Hand the project over
        </Button>
        <Button onClick={close}>Cancel</Button>
      </Buttons>
      {failed !== null && <p role="alert">{failed}</p>}
    </Form>
  );
}
