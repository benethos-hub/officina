import { signOut } from "../api/session";
import type { User } from "../api/session";
import { Icon } from "../blocks/Icon";
import { Menu, MenuItem, MenuLine } from "../blocks/Menu";
import { page, useUser } from "../live/session";
import { ALL_SETTINGS, PROFILE, USERS } from "./address";
import { useColours } from "./colours";
import type { Colours } from "./colours";
import { useSending } from "./sending";

const COLOURS: [Colours, string][] = [
  ["light", "Light"],
  ["dark", "Dark"],
  ["system", "As the system"],
];

/**
 * The menu of the account at the foot of the bar.
 *
 * It shows who is signed in, holds the choice of the colours and ends the session. A server
 * of an earlier version knows no users. The menu then marks what comes with signing in.
 */
export function AccountMenu({ onSettings }: { onSettings: boolean }) {
  const [colours, setColours] = useColours();
  const user = useUser();
  const { failed, send } = useSending();
  const button = (
    <>
      <span className="letter round">
        {user === null ? <Icon name="person" /> : user.name.slice(0, 1)}
      </span>
      <span className="label">
        {user?.name ?? "Account"}
        <small>{failed === null ? sayStanding(user) : `Not signed out. ${failed}`}</small>
      </span>
      <Icon name="updown" />
    </>
  );
  return (
    <Menu label="Account" button={button} upwards>
      {user === null ? (
        <MenuItem icon="person" later="not available yet">
          Your profile
        </MenuItem>
      ) : (
        <MenuItem icon="person" href={PROFILE}>
          Your profile
        </MenuItem>
      )}
      <MenuItem icon="settings" href={ALL_SETTINGS} current={onSettings}>
        Settings for all projects
      </MenuItem>
      {user?.administrator === true && (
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
      <SignOut
        known={user !== null}
        act={() => {
          void send(async () => {
            await signOut();
            page.beginAnew();
          });
        }}
      />
    </Menu>
  );
}

function sayStanding(user: User | null): string {
  if (user === null) return "Nobody is signed in";
  return user.administrator ? "Administrator" : "Signed in";
}

function SignOut({ known, act }: { known: boolean; act: () => void }) {
  return known ? (
    <MenuItem icon="out" act={act}>
      Sign out
    </MenuItem>
  ) : (
    <MenuItem icon="out" later="not available yet">
      Sign out
    </MenuItem>
  );
}
