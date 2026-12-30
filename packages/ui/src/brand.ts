// The name and the icon of the project. The source of the icon lies with the other pictures
// of the repository.

import icon from "../../../assets/brand/icon.svg";

/** The name, as a person reads it. `index.html` has it too. */
export const NAME = "Officina";

/** The address of the icon, for a picture on a page. */
export const ICON = icon;

/** Give the tab of the browser the icon. */
export function showIcon() {
  const known = document.head.querySelector<HTMLLinkElement>("link[rel='icon']");
  const link = known ?? document.createElement("link");
  link.rel = "icon";
  link.type = "image/svg+xml";
  link.href = ICON;
  if (known === null) document.head.append(link);
}
