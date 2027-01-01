import type { ProjectDefaults } from "../api/types";
import type { MemoryMode, Mode } from "../api/types";
import { Check, Input, Select } from "../blocks/Form";
import { MAX_PART_OF_TASK } from "../live/projects";

export const WHO: Record<Mode, string> = {
  manual: "a person",
  auto: "the coordinator, a person when it is unsure",
  ai: "the coordinator",
};
const MODES = (["manual", "auto", "ai"] as const).map((one) => [one, WHO[one]] as const);
/** Of a point for the memory the coordinator can ask a person in any case. */
const MODES_OF_MEMORY = (["manual", "auto"] as const).map((one) => [one, WHO[one]] as const);

/** When the coordinator goes on by itself. */
export const HEARS_WHEN =
  "It goes on by itself when a thread ends that it opened or gave a task. Of any other thread it reads in its next run.";

export const MEGABYTE = 1_000_000;

/** The values as a form holds them. A field for a number holds what a person typed. */
export interface ValuesTyped {
  results: Mode;
  questions: Mode;
  memory: MemoryMode;
  pinned_size: string;
  directory_size: string;
  thread_points_size: string;
  megabytes: string;
  coordinator_model: string;
  notices: boolean;
  threads_at_work: string;
  lasting_branches: boolean;
}

export function typedOf(values: ProjectDefaults): ValuesTyped {
  return {
    results: values.results,
    questions: values.questions,
    memory: values.memory,
    pinned_size: String(values.pinned_size),
    directory_size: String(values.directory_size),
    thread_points_size: String(values.thread_points_size),
    megabytes: String(values.archive_size / MEGABYTE),
    coordinator_model: values.coordinator_model ?? "",
    notices: values.notices,
    threads_at_work: String(values.threads_at_work),
    lasting_branches: values.lasting_branches,
  };
}

/** The values as the server takes them. The form does not change the skills. */
export function valuesOf(typed: ValuesTyped, before: ProjectDefaults): ProjectDefaults {
  const model = typed.coordinator_model.trim();
  return {
    results: typed.results,
    questions: typed.questions,
    memory: typed.memory,
    pinned_size: Number(typed.pinned_size),
    thread_points_size: Number(typed.thread_points_size),
    directory_size: Number(typed.directory_size),
    archive_size: Math.round(Number(typed.megabytes) * MEGABYTE),
    skills: before.skills,
    coordinator_model: model === "" ? null : model,
    notices: typed.notices,
    threads_at_work: Number(typed.threads_at_work),
    lasting_branches: typed.lasting_branches,
  };
}

interface Props {
  values: ValuesTyped;
  change: (values: ValuesTyped) => void;
  /** The form asks for the branches of threads elsewhere. */
  withoutBranches?: boolean;
}

/** The fields for the values of a new project, in the settings and in the form of one. */
export function ValueFields({ values, change, withoutBranches = false }: Props) {
  function text(name: Exclude<keyof ValuesTyped, "notices" | "lasting_branches">) {
    return {
      value: values[name],
      change(value: string) {
        change({ ...values, [name]: value });
      },
    };
  }
  const size = { type: "number", required: true, min: 0, max: MAX_PART_OF_TASK, short: true };
  return (
    <>
      <Select label="Who confirms the result of a thread" {...text("results")} choices={MODES} />
      <Select label="Who answers the question of a thread" {...text("questions")} choices={MODES} />
      <Select
        label="Who takes a point into the memory"
        {...text("memory")}
        choices={MODES_OF_MEMORY}
      />
      <Input
        label="Model of the coordinator"
        {...text("coordinator_model")}
        short
        placeholder="the one of its type"
      />
      <Check
        label="The coordinator hears when a thread comes to rest or asks"
        hint={HEARS_WHEN}
        checked={values.notices}
        change={(notices) => {
          change({ ...values, notices });
        }}
      />
      <Input
        label="Threads that work side by side"
        {...text("threads_at_work")}
        short
        type="number"
        required
        min={1}
        max={20}
      />
      {!withoutBranches && (
        <Check
          label="Each thread gets a branch with a lasting name"
          checked={values.lasting_branches}
          change={(lasting_branches) => {
            change({ ...values, lasting_branches });
          }}
        />
      )}
      <Input label="Characters of the pinned entries" {...text("pinned_size")} {...size} />
      <Input
        label="Characters of the directory of the memory"
        {...text("directory_size")}
        {...size}
      />
      <Input
        label="Characters of the points of a thread"
        {...text("thread_points_size")}
        {...size}
      />
      <Input
        label="Megabytes of the archive of the memory"
        {...text("megabytes")}
        short
        type="number"
        required
        min={1}
        max={1000}
        step="any"
      />
    </>
  );
}
