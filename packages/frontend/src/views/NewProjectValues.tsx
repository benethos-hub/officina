import { useState } from "react";

import type { ProjectDefaults } from "../api/types";
import { Button, Buttons } from "../blocks/Button";
import { Card, Fact, Facts } from "../blocks/Card";
import { Form } from "../blocks/Form";
import type { Keep } from "./keep";
import { useSending } from "./sending";
import { saySize } from "./size";
import { ValueFields, WHO, typedOf, valuesOf } from "./ValueFields";

interface Props {
  values: ProjectDefaults;
  /** Null for a user who may not change the settings. */
  keep: Keep | null;
}

/** The values with which the form of a new project begins, with a way to change them. */
export function NewProjectValues({ values, keep }: Props) {
  const [changing, setChanging] = useState(false);
  return (
    <Card
      title="Coordinator, threads and memory"
      tools={
        keep !== null &&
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
      {keep !== null && changing ? (
        <Fields
          values={values}
          keep={keep}
          done={() => {
            setChanging(false);
          }}
        />
      ) : (
        <Shown values={values} />
      )}
      <p className="hint">
        The form for a new project begins with these values, and each can be changed there. A
        project that exists keeps its own.
      </p>
    </Card>
  );
}

interface FieldsProps {
  values: ProjectDefaults;
  keep: Keep;
  done: () => void;
}

function Shown({ values }: { values: ProjectDefaults }) {
  const threads = values.threads_at_work;
  return (
    <Facts stacks>
      <Fact name="Results">confirmed by {WHO[values.results]}</Fact>
      <Fact name="Questions">answered by {WHO[values.questions]}</Fact>
      <Fact name="Points">
        taken into the memory by {WHO[values.memory === "manual" ? "manual" : "auto"]}
      </Fact>
      <Fact name="Coordinator">with {values.coordinator_model ?? "the model of its type"}</Fact>
      <Fact name="Notices">
        {values.notices
          ? "the coordinator hears of each thread"
          : "the coordinator hears of nothing"}
      </Fact>
      <Fact name="Side by side">
        {threads === 1 ? "1 thread" : `up to ${String(threads)} threads`}
      </Fact>
      <Fact name="Branches">
        {values.lasting_branches
          ? "each thread gets one with a lasting name"
          : "each run gets one of its own"}
      </Fact>
      <Fact name="Memory">
        {values.pinned_size.toLocaleString()} characters of pinned entries,{" "}
        {values.directory_size.toLocaleString()} of the directory of the others,{" "}
        {values.thread_points_size.toLocaleString()} of the points of a thread, an archive
        of {saySize(values.archive_size)}
      </Fact>
      <Fact name="Skills">
        {values.skills === "all"
          ? "every skill that the server read"
          : values.skills.length === 0
            ? "none"
            : values.skills.join(", ")}
      </Fact>
    </Facts>
  );
}

function Fields({ values, keep, done }: FieldsProps) {
  const [typed, setTyped] = useState(() => typedOf(values));
  const { sending, failed, send } = useSending();

  function save() {
    void send(async () => {
      await keep({ new_project: valuesOf(typed, values) });
      done();
    });
  }

  return (
    <Form label="Change what a new project begins with" send={save}>
      <ValueFields values={typed} change={setTyped} />
      <Buttons>
        <Button look="main" type="submit" disabled={sending}>
          Keep the values
        </Button>
        <Button onClick={done}>Cancel</Button>
      </Buttons>
      {failed !== null && <p role="alert">{failed}</p>}
    </Form>
  );
}
