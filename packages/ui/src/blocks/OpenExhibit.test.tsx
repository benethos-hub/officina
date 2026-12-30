import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { LargePages, LargePicture, LargeText, NotShown, OpenExhibit } from "./OpenExhibit";

afterEach(cleanup);

test("the window names the thing and what can be done with it", () => {
  const close = vi.fn();
  render(
    <OpenExhibit
      name="report.md"
      about="Markdown text, 3 MB"
      sign={<i>MD</i>}
      tools={<button type="button">Download</button>}
      hint="This is the beginning."
      fills={false}
      close={close}
    >
      <LargeText>Two rows.</LargeText>
    </OpenExhibit>,
  );
  const dialog = screen.getByRole("dialog", { name: "Preview of report.md" });
  expect(dialog.className).toBe("card dialog openexhibit");
  expect(dialog.querySelector("header")?.textContent).toBe(
    "MDreport.mdMarkdown text, 3 MBDownloadCloseThis is the beginning.",
  );
  expect(dialog.querySelector(".largetext")?.textContent).toBe("Two rows.");
  fireEvent.click(within(dialog).getByRole("button", { name: "Close" }));
  expect(close).toHaveBeenCalledOnce();
});

test("a picture and pages take all the room there is", () => {
  render(
    <OpenExhibit name="a.pdf" about="PDF" sign={<i>PDF</i>} tools={null} fills close={vi.fn()}>
      <LargePages address="blob:one" title="a.pdf" />
    </OpenExhibit>,
  );
  expect(screen.getByRole("dialog").className).toBe("card dialog openexhibit fills");
  expect(screen.getByRole("dialog").querySelector(".hint")).toBeNull();
  const pages = screen.getByTitle("a.pdf");
  expect(pages.getAttribute("src")).toBe("blob:one");
  // With this attribute the browser starts no viewer, whatever the attribute allows.
  expect(pages.hasAttribute("sandbox")).toBe(false);
});

test("a picture that cannot be shown gives its place away", () => {
  const instead = <NotShown sign={<i>SVG</i>}>No picture.</NotShown>;
  render(<LargePicture address="/plan.svg" words="plan.svg" scales instead={instead} />);
  const picture = screen.getByAltText("plan.svg");
  expect(picture.getAttribute("src")).toBe("/plan.svg");
  expect(picture.className).toBe("scales");
  fireEvent.error(picture);
  expect(screen.queryByAltText("plan.svg")).toBeNull();
  expect(screen.getByText("No picture.").parentElement?.textContent).toBe("SVGNo picture.");
  cleanup();
  render(<LargePicture address="/a.png" words="a.png" scales={false} instead={instead} />);
  expect(screen.getByAltText("a.png").className).toBe("");
});
