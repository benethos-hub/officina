import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { Bar, BarEntry, BarHead, BarNav, BarSearch, BarSection, BarState } from "./Bar";
import { IconButton } from "./Button";

afterEach(cleanup);

function show(narrow: boolean, flip = vi.fn()) {
  return render(
    <Bar narrow={narrow}>
      <BarHead icon="icon.svg" name="agent-xt" home="#/overview" narrow={narrow} flip={flip} />
      <BarNav label="Pages">
        <BarSection title="All projects">
          <BarEntry icon="home" href="#/overview" label="Overview" />
          <BarEntry
            icon="inbox"
            href="#/waiting"
            label="Waiting for you"
            title="Waiting for you, in all projects"
            count={3}
            look="wait"
          />
          <BarEntry icon="pulse" href="#/working" label="Working now" count={0} look="run" />
        </BarSection>
        <BarSection title="Project" tools={<IconButton icon="plus" label="New project" />}>
          <BarEntry icon="threads" href="#/projects/p/threads" label="Threads" current count={4} />
        </BarSection>
      </BarNav>
      <BarState look="ok">Connected to the server</BarState>
    </Bar>,
  );
}

test("the bar has groups of entries under their titles", () => {
  show(false);
  const pages = within(screen.getByRole("navigation", { name: "Pages" }));
  const all = within(pages.getByRole("region", { name: "All projects" }));
  expect(all.getByRole("heading", { level: 3 }).textContent).toBe("All projects");
  expect(all.getAllByRole("link").map((link) => link.getAttribute("href"))).toEqual([
    "#/overview",
    "#/waiting",
    "#/working",
  ]);
  const project = within(pages.getByRole("region", { name: "Project" }));
  expect(project.getByRole("button", { name: "New project" })).toBeTruthy();
});

test("an entry names its page, counts and marks the page that is open", () => {
  show(false);
  const waiting = screen.getByRole("link", { name: "Waiting for you 3" });
  expect(waiting.getAttribute("title")).toBe("Waiting for you, in all projects");
  expect(waiting.querySelector(".count")?.className).toBe("count wait");
  expect(waiting.getAttribute("aria-current")).toBeNull();
  // A count of nothing is not shown.
  const working = screen.getByRole("link", { name: "Working now" });
  expect(working.querySelector(".count")).toBeNull();
  expect(working.getAttribute("title")).toBe("Working now");
  const threads = screen.getByRole("link", { name: "Threads 4" });
  expect(threads.getAttribute("aria-current")).toBe("page");
});

test("the head leads home and makes the bar narrow or wide", () => {
  const flip = vi.fn();
  const wide = show(false, flip);
  expect(wide.container.querySelector("aside")?.className).toBe("side");
  const home = wide.container.querySelector(".brand a");
  expect(home?.getAttribute("href")).toBe("#/overview");
  expect(home?.querySelector("img")?.getAttribute("src")).toBe("icon.svg");
  fireEvent.click(screen.getByRole("button", { name: "Make the bar narrow" }));
  expect(flip).toHaveBeenCalledOnce();
  cleanup();
  const narrow = show(true, flip);
  expect(narrow.container.querySelector("aside")?.className).toBe("side narrow");
  expect(screen.getByRole("button", { name: "Make the bar wide" })).toBeTruthy();
});

test("the foot says how the connection stands", () => {
  show(false);
  const state = screen.getByRole("status");
  expect(state.textContent).toBe("Connected to the server");
  expect(state.querySelector(".dot")?.className).toBe("dot ok");
});

test("the way to the search names the keys that open it", () => {
  const open = vi.fn();
  render(
    <Bar narrow={false}>
      <BarSearch keys="Ctrl K" open={open} />
    </Bar>,
  );
  const button = screen.getByRole("button", { name: /Search/ });
  expect(button.title).toBe("Search");
  expect(button.querySelector("kbd")?.textContent).toBe("Ctrl K");
  fireEvent.click(button);
  expect(open).toHaveBeenCalledTimes(1);
});
