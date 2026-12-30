import { keep, useKept } from "./kept";

const PLACE = "officina-colours";
const CHOICES = ["light", "dark", "system"] as const;

export type Colours = (typeof CHOICES)[number];

function chosen(value: string | null): Colours {
  return CHOICES.find((one) => one === value) ?? "system";
}

/** Give the page the colours that were chosen in this browser before. */
export function applyColours(choice = chosen(localStorage.getItem(PLACE))) {
  const page = document.documentElement;
  if (choice === "system") delete page.dataset.colours;
  else page.dataset.colours = choice;
}

/** The choice between light and dark, and how to change it. The browser keeps it. */
export function useColours(): [Colours, (next: Colours) => void] {
  const choice = chosen(useKept(PLACE));
  return [
    choice,
    (next) => {
      keep(PLACE, next);
      applyColours(next);
    },
  ];
}
