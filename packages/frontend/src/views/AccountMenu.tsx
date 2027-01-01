import { signOut } from "../api/session";
import { Icon } from "../blocks/Icon";
import { Menu, MenuItem, MenuLine } from "../blocks/Menu";
import { page, useUser } from "../live/session";
import { ALL_SETTINGS, PROFILE, USERS } from "./address";
import { useColours } from "./colours";
import type { Colours } from "./colours";
import { isAdministrator } from "./role";
import { useSending } from "./sending";

const COLOURS: [Colours, string][] = [
  ["light", "Light"],
  ["dark", "Dark"],
  ["system", "As the system"],
];

/**
 * The menu of the account at the foot of the bar.
 *
 * It shows who is signed in, holds the choice of the colours and ends the session.
 */
export function AccountMenu({ onSettings }: { onSettings: boolean }) {
  const [colours, setColours] = useColours();
  const user = useUser();
  const administrator = isAdministrator(user);
  const { failed, send } = useSending();
  const button = (
    <>
      <span className="letter round">{user.name.slice(0, 1)}</span>
      <span className="label">
        {user.name}
        <small>
          {failed === null
            ? administrator
              ? "Administrator"
              : "Signed in"
            : `Not signed out. ${failed}`}
        </small>
      </span>
      <Icon name="updown" />
    </>
  );
  return (
    <Menu label="Account" button={button} upwards>
      <MenuItem icon="person" href={PROFILE}>
        Your profile
      </MenuItem>
      <MenuItem icon="settings" href={ALL_SETTINGS} current={onSettings}>
        Settings for all projects
      </MenuItem>
      {administrator && (
        <MenuItem icon="users" href={USERS}>
          Users
        </MenuItem>
      )}
      <MenuLine />
      {COLOURS.map(([choice, label]) => (
        <MenuItem
          key={choice}
          icon="colours"
          current={choice === colours}
          act={() => {
            setColours(choice);
          }}
        >
          {label}
        </MenuItem>
      ))}
      <MenuLine />
      <MenuItem
        icon="out"
        act={() => {
          void send(async () => {
            await signOut();
            page.beginAnew();
          });
        }}
      >
        Sign out
      </MenuItem>
    </Menu>
  );
}
