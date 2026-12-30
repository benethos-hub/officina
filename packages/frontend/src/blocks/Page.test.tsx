import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import {
  Beside,
  BesideRow,
  Columns,
  None,
  Page,
  Section,
  Sheet,
  Sides,
  Tools,
} from "./Page";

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

test("a part can count beside its title, or show no title", () => {
  render(
    <Sheet>
      <Section title="Waiting for you" mark={<span>3</span>}>
        cards
      </Section>
      <Section title="What waits for you" bare>
        <None>Nothing waits for you.</None>
      </Section>
    </Sheet>,
  );
  expect(screen.getByRole("heading", { level: 2 }).textContent).toBe("Waiting for you 3");
  const bare = screen.getByRole("region", { name: "What waits for you" });
  expect(within(bare).queryByRole("heading")).toBeNull();
  expect(within(bare).getByText("Nothing waits for you.").className).toBe("none");
});

test("a part that a link leads to is in sight and has the focus", () => {
  const scroll = vi.spyOn(Element.prototype, "scrollIntoView");
  const { rerender } = render(<Section title="Notes">None yet.</Section>);
  const part = screen.getByRole("region", { name: "Notes" });
  expect(scroll).not.toHaveBeenCalled();
  expect(part.hasAttribute("tabindex")).toBe(false);
  rerender(
    <Section title="Notes" led>
      None yet.
    </Section>,
  );
  expect(scroll.mock.contexts).toEqual([part]);
  expect(document.activeElement).toBe(part);
  scroll.mockRestore();
});

test("the columns beside a history are named", () => {
  const { container } = render(
    <Columns three>
      <div className="talk">timeline</div>
      <Sides>
        <Beside label="Agents" left>
          tree
        </Beside>
        <Beside label="The agent that is picked">
          <BesideRow href="#/runs/a" title="Run 1" state={<span>finished</span>} />
        </Beside>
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
  const row = within(picked).getByRole("link");
  expect([row.className, row.getAttribute("href"), row.textContent]).toEqual([
    "row",
    "#/runs/a",
    "Run 1finished",
  ]);
});
