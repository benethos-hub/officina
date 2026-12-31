import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import {
  Button,
  Buttons,
  DownloadButton,
  HintedButton,
  HintedButtons,
  IconButton,
} from "./Button";

afterEach(cleanup);

test("a button submits nothing unless it is told to", () => {
  const done = vi.fn();
  render(
    <form onSubmit={done}>
      <Buttons>
        <Button>Cancel</Button>
        <Button look="main" small disabled>
          Keep
        </Button>
      </Buttons>
    </form>,
  );
  const cancel = screen.getByRole<HTMLButtonElement>("button", { name: "Cancel" });
  expect(cancel.type).toBe("button");
  expect(cancel.className).toBe("btn");
  expect(cancel.parentElement?.className).toBe("buttons");
  fireEvent.click(cancel);
  expect(done).not.toHaveBeenCalled();
  const keep = screen.getByRole<HTMLButtonElement>("button", { name: "Keep" });
  expect(keep.className).toBe("btn main small");
  expect(keep.disabled).toBe(true);
});

test("a button with a sign alone is named for a screen reader", () => {
  const clicked = vi.fn();
  render(<IconButton icon="plus" label="New project" onClick={clicked} />);
  const button = screen.getByRole("button", { name: "New project" });
  expect(button.getAttribute("title")).toBe("New project");
  fireEvent.click(button);
  expect(clicked).toHaveBeenCalledOnce();
});

test("a sign can stand before the word of a button", () => {
  render(
    <Button small icon="preview">
      Preview
    </Button>,
  );
  const button = screen.getByRole("button", { name: "Preview" });
  expect(button.className).toBe("btn small signed");
  expect(button.firstElementChild?.getAttribute("data-icon")).toBe("preview");
});

test("a button for a download is a link that says what it downloads", () => {
  render(<DownloadButton href="/files/fees.csv" what="fees.csv" />);
  const link = screen.getByRole("link", { name: "Download fees.csv" });
  expect(link.getAttribute("href")).toBe("/files/fees.csv");
  expect(link.hasAttribute("download")).toBe(true);
  expect(link.textContent).toBe("Download");
  expect(link.className).toBe("btn small signed");
});

test("the download of a page has the full size and names what it downloads", () => {
  render(<DownloadButton named href="/results/download" what="all results" />);
  const link = screen.getByRole("link", { name: "Download all results" });
  expect(link.textContent).toBe("Download all results");
  expect(link.className).toBe("btn signed");
});

test("a button says what follows from it, also to a screen reader", () => {
  const { container } = render(
    <HintedButtons>
      <HintedButton hint="The thread stays open." disabled>
        Wait
      </HintedButton>
      <HintedButton hint="Nobody can write to it any more.">Close it</HintedButton>
    </HintedButtons>,
  );
  expect(container.firstElementChild?.className).toBe("hintedbuttons");
  const wait = screen.getByRole<HTMLButtonElement>("button", {
    name: "Wait",
    description: "The thread stays open.",
  });
  expect(wait.disabled).toBe(true);
  const close = { name: "Close it", description: "Nobody can write to it any more." };
  expect(screen.getByRole("button", close).className).toBe("btn");
});
