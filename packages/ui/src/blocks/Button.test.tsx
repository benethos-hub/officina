import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { Button, Buttons, IconButton } from "./Button";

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
