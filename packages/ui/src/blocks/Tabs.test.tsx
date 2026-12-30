import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import { Tabs } from "./Tabs";

afterEach(cleanup);

test("the tab that is open is marked, and numbers stand behind the words", () => {
  render(
    <Tabs
      label="Context of parking"
      open="#/files"
      tabs={[
        { label: "Memory", address: "#/memory", icon: "memory", count: 12, waiting: 2 },
        { label: "Files", address: "#/files", icon: "files", count: 0, waiting: 0 },
        { label: "Settings", address: "#/settings", icon: "settings", title: "All of them" },
      ]}
    />,
  );
  expect(screen.getByRole("navigation", { name: "Context of parking" })).toBeTruthy();
  const tabs = screen.getAllByRole("link");
  expect(tabs.map((tab) => tab.textContent)).toEqual(["Memory 12 2", "Files", "Settings"]);
  expect(tabs.map((tab) => tab.getAttribute("aria-current"))).toEqual([null, "page", null]);
  expect(tabs[2]?.title).toBe("All of them");
  // What waits for a person has another colour than what there is.
  expect(screen.getByText("12").className).toBe("count");
  expect(screen.getByText("2").className).toBe("count wait");
});
