import { Icon } from "../blocks/Icon";
import { Menu, MenuItem, MenuLine } from "../blocks/Menu";
import { useColours } from "./colours";
import type { Colours } from "./colours";

const COLOURS: [Colours, string][] = [
  ["light", "Light"],
  ["dark", "Dark"],
  ["system", "As the system"],
];

/**
 * The menu of the account at the foot of the bar.
 *
 * The server knows no accounts yet. The menu holds the choice of the colours, and
 * it marks what comes with signing in.
 */
export function AccountMenu() {
  const [colours, setColours] = useColours();
  const button = (
    <>
      <span className="letter round">
        <Icon name="person" />
      </span>
      <span className="label">
        Account<small>Nobody is signed in</small>
      </span>
      <Icon name="updown" />
    </>
  );
  return (
    <Menu label="Account" button={button} upwards>
      <MenuItem icon="person" later="not available yet">
        Your profile
      </MenuItem>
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
      <MenuItem icon="out" later="not available yet">
        Sign out
      </MenuItem>
    </Menu>
  );
}
