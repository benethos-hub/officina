import { useState } from "react";

const PLACE = "agent-xt-colours";
const CHOICES = ["system", "light", "dark"] as const;

type Choice = (typeof CHOICES)[number];

function stored(): Choice {
  const value = localStorage.getItem(PLACE);
  return CHOICES.find((one) => one === value) ?? "system";
}

/** Give the page the colours that were chosen in this browser before. */
export function applyColours(choice: Choice = stored()) {
  const page = document.documentElement;
  if (choice === "system") delete page.dataset.colours;
  else page.dataset.colours = choice;
}

/** The choice between light and dark. The browser keeps it. */
export function Colours() {
  const [choice, setChoice] = useState(stored);
  return (
    <select
      aria-label="Colours"
      value={choice}
      onChange={(changed) => {
        const next = CHOICES.find((one) => one === changed.target.value) ?? "system";
        localStorage.setItem(PLACE, next);
        applyColours(next);
        setChoice(next);
      }}
    >
      <option value="system">As the system</option>
      <option value="light">Light</option>
      <option value="dark">Dark</option>
    </select>
  );
}
