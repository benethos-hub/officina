import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import { Beside, Columns, Page, Section, Sheet, Sides, Tools } from "./Page";

afterEach(cleanup);

test("a page of lists has a band for its filters and parts under titles", () => {
  render(
    <Page>
      <Tools slim>filters</Tools>
      <Sheet slim>
        <Section title="Projects" tools={<button type="button">New project</button>}>
          tiles
        </Section>
      </Sheet>
    </Page>,
  );
  expect(screen.getByText("filters").className).toBe("tools slim");
  const part = screen.getByRole("region", { name: "Projects" });
  expect(part.parentElement?.className).toBe("sheet slim");
  expect(within(part).getByRole("heading", { level: 2 }).textContent).toBe("Projects");
  expect(within(part).getByRole("button", { name: "New project" })).toBeTruthy();
  expect(part.textContent).toContain("tiles");
});

test("the columns beside a history are named", () => {
  const { container } = render(
    <Columns three>
      <div className="talk">timeline</div>
      <Sides>
        <Beside label="Agents" left>
          tree
        </Beside>
        <Beside label="The agent that is picked">card</Beside>
      </Sides>
    </Columns>,
  );
  expect(container.firstElementChild?.className).toBe("columns three");
  expect(screen.getByRole("complementary", { name: "Agents" }).className).toBe(
    "beside left",
  );
  const picked = screen.getByRole("complementary", { name: "The agent that is picked" });
  expect(picked.className).toBe("beside");
  expect(picked.parentElement?.className).toBe("sides");
});
