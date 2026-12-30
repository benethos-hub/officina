import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { PageHead } from "./PageHead";
import { Tabs } from "./Tabs";
import type { Tab } from "./Tabs";
import { useTabTitle } from "./tabTitle";

afterEach(cleanup);

const TAB: Tab = { label: "Threads", address: "#/projects/p/threads", icon: "threads" };
const TABS: Tab[] = [
  { label: "Console", address: "#/projects/p", icon: "console" },
  { ...TAB, count: 4 },
];

function Frame({ children }: { children: React.ReactNode }) {
  useTabTitle((within) => (within === "p" ? 2 : 5));
  return children;
}

test("the head names the way to its page and links each page above it", () => {
  const steps = [
    { label: "Overview", address: "#/overview" },
    { label: "parking", address: "#/projects/p" },
    { label: "Count cars" },
  ];
  render(<PageHead steps={steps} title="Count cars" lead="The coordinator opened it." />);
  const path = screen.getByRole("navigation", { name: "Path" });
  expect(path.textContent).toBe("Overview / parking / Count cars");
  const ways = within(path)
    .getAllByRole("link")
    .map((link) => link.getAttribute("href"));
  expect(ways).toEqual(["#/overview", "#/projects/p"]);
  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Count cars");
  expect(screen.getByText("The coordinator opened it.").className).toBe("lead");
});

test("two steps of the way can lead to one page", () => {
  const said = vi.spyOn(console, "error").mockImplementation(() => undefined);
  const project = { label: "parking", address: "#/projects/p" };
  const steps = [project, { ...project, label: "Console" }, { label: "Run 2" }];
  render(<PageHead steps={steps} title="Run 2" />);
  const path = screen.getByRole("navigation", { name: "Path" });
  expect(path.textContent).toBe("parking / Console / Run 2");
  // React would lose one of them when the page is drawn anew.
  expect(said).not.toHaveBeenCalled();
  said.mockRestore();
});

test("the pages that stand side by side are tabs, and a second row stands below them", () => {
  const second = <Tabs label="Threads" tabs={[{ ...TAB, label: "Open" }]} />;
  render(
    <PageHead title="parking" tabs={TABS} open="#/projects/p/threads" under={second}>
      <button type="button">New thread</button>
    </PageHead>,
  );
  const [first, below] = screen.getAllByRole("navigation");
  expect(first?.getAttribute("aria-label")).toBe("Pages of parking");
  const open = within(screen.getByRole("navigation", { name: "Pages of parking" }));
  expect(open.getByRole("link", { current: "page" }).textContent).toBe("Threads 4");
  expect(first?.nextSibling).toBe(below);
  expect(below?.textContent).toBe("Open");
  expect(screen.getByRole("button", { name: "New thread" })).toBeTruthy();
  expect(screen.queryByRole("navigation", { name: "Path" })).toBeNull();
});

test("the head names its page in the tab of the browser", () => {
  const { rerender } = render(
    <Frame>
      <PageHead title="Run 2" tabName="Run 2 - Count cars" within="p" />
    </Frame>,
  );
  expect(document.title).toBe("(2) Run 2 - Count cars - Officina");
  rerender(
    <Frame>
      <PageHead title="Overview" />
    </Frame>,
  );
  expect(document.title).toBe("(5) Overview - Officina");
});
