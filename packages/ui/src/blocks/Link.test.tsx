import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import { ButtonLink, Link } from "./Link";

afterEach(cleanup);

test("a link leads somewhere and can look like a button", () => {
  render(
    <>
      <Link href="#/runs">All runs</Link>
      <ButtonLink href="#/overview/new">New project</ButtonLink>
      <ButtonLink href="#/runs" main>
        New run
      </ButtonLink>
    </>,
  );
  const [plain, button, main] = screen.getAllByRole("link");
  expect([plain?.className, plain?.getAttribute("href")]).toEqual(["link", "#/runs"]);
  expect([button?.className, button?.getAttribute("href")]).toEqual([
    "btn",
    "#/overview/new",
  ]);
  expect(main?.className).toBe("btn main");
});
