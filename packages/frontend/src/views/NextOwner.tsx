import { Select } from "../blocks/Form";
import { useActiveUsers } from "../live/users";
import { showHidden } from "./hidden";

interface Props {
  label: string;
  /** The id of the owner until now. */
  before: string;
  /** The id of the user who is picked, or an empty text. */
  picked: string;
  pick: (userId: string) => void;
}

/** The choice of the user who gets a project. Only an active user can be picked. */
export function NextOwner({ label, before, picked, pick }: Props) {
  const users = useActiveUsers();
  const others = (users ?? []).filter((one) => one.id !== before);
  const nobody =
    users === null
      ? "The users are loading."
      : others.length === 0
        ? "There is no other user"
        : "Pick a user";
  return (
    <Select
      label={label}
      value={picked}
      change={pick}
      required
      choices={[
        ["", nobody] as const,
        ...others.map(({ id, name }) => [id, showHidden(name)] as const),
      ]}
    />
  );
}
