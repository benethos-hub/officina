import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { Exhibit, Exhibits, PictureLook, SignLook, TextLook } from "./Exhibit";

afterEach(cleanup);

test("a low card has its sign before the name, and what can be done with it", () => {
  render(
    <Exhibits>
      <Exhibit
        name="offer.docx"
        about="Word document, 43 kB"
        from="From a thread"
        sign={<i>DOCX</i>}
        tools={<button type="button">Download</button>}
      />
      <Exhibit name="notes.zip" about="ZIP archive" sign={<i>ZIP</i>} />
    </Exhibits>,
  );
  const [offer, notes] = screen.getAllByRole("listitem");
  expect(offer?.textContent).toBe("DOCXoffer.docxWord document, 43 kBFrom a threadDownload");
  expect(offer?.querySelector(".look")).toBeNull();
  expect(notes?.textContent).toBe("ZIPnotes.zipZIP archive");
  expect(notes?.querySelector(".captiontools")).toBeNull();
});

test("a look stands above the name in place of the sign, and nothing in it is used", () => {
  render(
    <Exhibits>
      <Exhibit
        name="report.md"
        about="Markdown text"
        sign={<i>MD</i>}
        look={
          <TextLook>
            <a href="https://docs.example/">A link</a>
          </TextLook>
        }
      />
    </Exhibits>,
  );
  const card = screen.getByRole("listitem");
  expect(card.textContent).toBe("A linkreport.mdMarkdown text");
  const look = card.querySelector(".look");
  expect(look?.className).toBe("look");
  expect(look?.firstElementChild?.hasAttribute("inert")).toBe(true);
  expect(look?.firstElementChild?.firstElementChild?.className).toBe("textlook");
});

test("a click on the look can open more", () => {
  const open = vi.fn();
  render(
    <Exhibit
      name="plan.png"
      about="PNG picture"
      sign={<i>PNG</i>}
      look={<SignLook>A plan</SignLook>}
      open={open}
      tools={<button type="button">Preview</button>}
    />,
  );
  const look = screen.getByRole("listitem").querySelector(".look");
  if (look === null) throw new Error("there is no look");
  expect(look.className).toBe("look opens");
  fireEvent.click(look);
  expect(open).toHaveBeenCalledOnce();
  // The buttons do what they say, and so does nothing else in the card.
  fireEvent.click(screen.getByText("plan.png"));
  expect(open).toHaveBeenCalledOnce();
});

test("a picture that cannot be shown gives its place to the sign", () => {
  const { rerender } = render(<PictureLook address="/plan.svg" instead={<i>SVG</i>} />);
  const picture = screen.getByAltText("");
  expect(picture.getAttribute("src")).toBe("/plan.svg");
  expect(picture.getAttribute("loading")).toBe("lazy");
  fireEvent.error(picture);
  expect(screen.queryByAltText("")).toBeNull();
  // The place stays the same one, so it keeps its height.
  expect(screen.getByText("SVG").parentElement?.className).toBe("picturelook");
  // Another picture is tried anew.
  rerender(<PictureLook address="/plan.svg?2" instead={<i>SVG</i>} />);
  expect(screen.getByAltText("").getAttribute("src")).toBe("/plan.svg?2");
});

test("a sign can stand in the place of a look", () => {
  const { container } = render(
    <SignLook>
      <i>TXT</i>
    </SignLook>,
  );
  const [look] = container.children;
  expect(look?.className).toBe("signlook");
  expect(within(container).getByText("TXT")).toBeTruthy();
});
