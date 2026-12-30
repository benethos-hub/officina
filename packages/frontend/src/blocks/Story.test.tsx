import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import { Button } from "./Button";
import { Story, StoryStep } from "./Story";

afterEach(cleanup);

test("what happened stands in order, each step with who did it and when", () => {
  render(
    <Story label="How it got here">
      <StoryStep what="Marked by an engineer" when="10:01">
        <p>Count in euros.</p>
      </StoryStep>
      <StoryStep what="Pinned by a person" tools={<Button small>Take it back</Button>} />
    </Story>,
  );
  const story = within(screen.getByRole("list", { name: "How it got here" }));
  const [first, last] = story.getAllByRole("listitem");
  expect(first?.querySelector(".step")?.textContent).toBe("Marked by an engineer10:01");
  expect(first?.textContent).toContain("Count in euros.");
  expect(last?.querySelector("small")).toBeNull();
  expect(story.getByRole("button", { name: "Take it back" })).toBeTruthy();
});
