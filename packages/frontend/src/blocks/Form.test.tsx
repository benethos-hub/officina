import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { useState } from "react";
import { afterEach, expect, test, vi } from "vitest";

import { Button } from "./Button";
import { Area, Check, FilePick, Form, Group, Input, Password, Select } from "./Form";

afterEach(cleanup);

test("each field stands under its name and tells what a person entered", () => {
  const change = vi.fn();
  render(
    <Form label="A new project" send={vi.fn()}>
      <Input label="Name" hint="It cannot be changed later." value="" change={change} short />
      <Area label="Instructions" value="Write English." change={change} rows={5} />
      <Select
        label="Results"
        value="person"
        change={change}
        choices={[
          ["person", "a person"],
          ["coordinator", "the coordinator"],
        ]}
      />
      <Check
        label="The system makes the repository"
        hint="A worker makes it."
        checked={false}
        change={change}
      />
      <Check label="It has a remote" checked disabled change={change} />
    </Form>,
  );
  expect(screen.getByRole("form", { name: "A new project" }).className).toBe("fields");
  const name = screen.getByLabelText<HTMLInputElement>("Name");
  expect(name.className).toBe("field short");
  expect(name.getAttribute("aria-describedby")).toBe(
    screen.getByText("It cannot be changed later.").id,
  );
  fireEvent.change(name, { target: { value: "parking" } });
  const area = screen.getByLabelText<HTMLTextAreaElement>("Instructions");
  expect([area.value, area.rows]).toEqual(["Write English.", 5]);
  expect(area.getAttribute("aria-describedby")).toBeNull();
  fireEvent.change(area, { target: { value: "Test first." } });
  fireEvent.change(screen.getByLabelText("Results"), { target: { value: "coordinator" } });
  const makes = screen.getByLabelText("The system makes the repository");
  expect(makes.getAttribute("aria-describedby")).toBe(
    screen.getByText("A worker makes it.").id,
  );
  fireEvent.click(makes);
  const remote = screen.getByLabelText<HTMLInputElement>("It has a remote");
  expect([remote.checked, remote.disabled]).toEqual([true, true]);
  expect(remote.getAttribute("aria-describedby")).toBeNull();
  expect(change.mock.calls).toEqual([["parking"], ["Test first."], ["coordinator"], [true]]);
});

test("a form is sent with its button, and the page does not load anew", () => {
  const send = vi.fn();
  render(
    <Form label="A note" send={send}>
      <Input label="Name" value="rates" change={vi.fn()} required />
      <button type="submit">Keep</button>
    </Form>,
  );
  const sent = fireEvent.submit(screen.getByRole("form"));
  expect(sent).toBe(false);
  expect(send).toHaveBeenCalledOnce();
});

test("a form that a person opened comes into sight as a whole", () => {
  const scroll = vi.spyOn(Element.prototype, "scrollIntoView");
  const fields = <Input label="Name" value="" change={vi.fn()} />;
  render(
    <Form label="Always there" send={vi.fn()} alwaysThere>
      {fields}
    </Form>,
  );
  expect(scroll).not.toHaveBeenCalled();
  render(
    <Form label="Opened" send={vi.fn()}>
      {fields}
    </Form>,
  );
  expect(scroll.mock.contexts).toEqual([screen.getByRole("form", { name: "Opened" })]);
  expect(scroll).toHaveBeenCalledWith({ block: "nearest" });
  expect(document.activeElement).toBe(screen.getAllByLabelText("Name")[1]);
  scroll.mockRestore();
});

test("what a form says of a refusal comes into sight, once for each refusal", () => {
  const scroll = vi.spyOn(Element.prototype, "scrollIntoView");
  const saying = (refusal: string | null, name = "") => (
    <Form label="A new project" send={vi.fn()} alwaysThere>
      <Input label="Name" value={name} change={vi.fn()} />
      {refusal !== null && <p role="alert">{refusal}</p>}
    </Form>
  );
  const { rerender } = render(saying(null));
  expect(scroll).not.toHaveBeenCalled();
  rerender(saying("The name is taken."));
  expect(scroll.mock.contexts).toEqual([screen.getByRole("alert")]);
  expect(scroll).toHaveBeenCalledWith({ block: "nearest" });
  // Whoever goes on writing is not moved.
  rerender(saying("The name is taken.", "p"));
  expect(scroll).toHaveBeenCalledOnce();
  rerender(saying(null, "parking"));
  rerender(saying("The name is taken too.", "parking"));
  expect(scroll).toHaveBeenCalledTimes(2);
  scroll.mockRestore();
});

test("a field for a file tells which file a person picked", () => {
  const pick = vi.fn();
  render(
    <Form label="Add a file" send={vi.fn()}>
      <FilePick label="File" hint="At most 20 MB." pick={pick} />
    </Form>,
  );
  const field = screen.getByLabelText("File");
  expect(field.getAttribute("type")).toBe("file");
  expect(field.getAttribute("aria-describedby")).toBe(
    screen.getByText("At most 20 MB.").id,
  );
  const file = new File(["a;b"], "my fees.csv", { type: "text/csv" });
  fireEvent.change(field, { target: { files: [file] } });
  expect(pick).toHaveBeenLastCalledWith(file);
  fireEvent.change(field, { target: { files: [] } });
  expect(pick).toHaveBeenLastCalledWith(null);
});

test("fields that belong together stand under a name of their own", () => {
  const remove = vi.fn();
  render(
    <Form label="Change the links" send={vi.fn()}>
      <Group
        label="Link 1"
        tools={
          <button type="button" onClick={remove}>
            Remove
          </button>
        }
      >
        <Input label="Name" value="docs" change={vi.fn()} />
      </Group>
      <Group label="Link 2">
        <Input label="Name" value="wiki" change={vi.fn()} />
      </Group>
    </Form>,
  );
  const [first, second] = screen.getAllByRole("group");
  expect(first?.querySelector("legend")?.textContent).toBe("Link 1");
  expect(within(screen.getByRole("group", { name: "Link 2" })).getByLabelText("Name")).toBe(
    second?.querySelector("input"),
  );
  expect(second?.querySelector(".grouptools")).toBeNull();
  fireEvent.click(within(screen.getByRole("group", { name: "Link 1" })).getByRole("button"));
  expect(remove).toHaveBeenCalledTimes(1);
});

test("choices that belong together stand below a name of their own", () => {
  const change = vi.fn();
  render(
    <Select
      label="State"
      value="a"
      change={change}
      choices={[["a", "the start"]]}
      groups={[
        { label: "Branches", choices: [["b", "main"]] },
        { label: "Tags", choices: [] },
      ]}
    />,
  );
  const groups = screen.getAllByRole("group");
  expect(groups.map((one) => one.getAttribute("label"))).toEqual(["Branches"]);
  fireEvent.change(screen.getByLabelText("State"), { target: { value: "b" } });
  expect(change).toHaveBeenCalledWith("b");
});

test("the first field has the focus when a person opens a form", () => {
  const button = render(<button type="button">Change</button>).getByRole("button");
  button.focus();
  const { unmount } = render(
    <Form label="A place" send={vi.fn()}>
      <Select label="Place" value="a" change={vi.fn()} choices={[["a", "a disk"]]} />
      <Input label="Name" value="" change={vi.fn()} />
    </Form>,
  );
  expect(document.activeElement).toBe(screen.getByLabelText("Place"));
  unmount();
  expect(document.activeElement).toBe(button);

  // A person who went on elsewhere stays there.
  const again = render(
    <Form label="A place" send={vi.fn()}>
      <Input label="Name" value="" change={vi.fn()} />
    </Form>,
  );
  const other = render(<input aria-label="Other" />).getByLabelText("Other");
  other.focus();
  again.unmount();
  expect(document.activeElement).toBe(other);
});

test("the focus goes back to a button that the form had replaced", () => {
  function Folders() {
    const [changing, setChanging] = useState(false);
    function turn() {
      setChanging(!changing);
    }
    return (
      <section>
        <Button>Other</Button>
        {!changing && <Button onClick={turn}>Change</Button>}
        {changing && (
          <Form label="Folders" send={turn}>
            <Input label="Name" value="" change={vi.fn()} />
          </Form>
        )}
      </section>
    );
  }
  render(<Folders />);
  const opener = screen.getByRole("button", { name: "Change" });
  opener.focus();
  fireEvent.click(opener);
  expect(document.activeElement).toBe(screen.getByLabelText("Name"));
  fireEvent.submit(screen.getByRole("form"));
  expect(opener.isConnected).toBe(false);
  expect(document.activeElement).toBe(screen.getByRole("button", { name: "Change" }));
});

test("a form that is a part of its page takes no focus", () => {
  render(
    <Form label="Take the project back" send={vi.fn()} alwaysThere>
      <Input label="Name" value="" change={vi.fn()} />
    </Form>,
  );
  expect(document.activeElement).toBe(document.body);
});

test("a password is hidden until a person wants to see it", () => {
  function Fields() {
    const [value, setValue] = useState("");
    return (
      <Form label="Sign in" send={vi.fn()} alwaysThere>
        <Password
          label="Password"
          hint="At least 12 characters."
          which="current"
          value={value}
          change={setValue}
          maxLength={200}
          required
        />
      </Form>
    );
  }
  render(<Fields />);
  const field = screen.getByLabelText<HTMLInputElement>("Password");
  expect([field.type, field.autocomplete, field.maxLength]).toEqual([
    "password",
    "current-password",
    200,
  ]);
  expect(field.required).toBe(true);
  expect(field.getAttribute("aria-describedby")).toBe(
    screen.getByText("At least 12 characters.").id,
  );
  fireEvent.change(field, { target: { value: "a long sentence" } });
  expect(field.value).toBe("a long sentence");
  // The button says what it does next, and of which field.
  fireEvent.click(screen.getByRole("button", { name: "Show: Password" }));
  expect([field.type, field.value]).toEqual(["text", "a long sentence"]);
  const hide = screen.getByRole("button", { name: "Hide: Password" });
  expect(hide.textContent).toBe("Hide");
  fireEvent.click(hide);
  expect(field.type).toBe("password");
  expect(screen.getByRole("button", { name: "Show: Password" }).textContent).toBe("Show");
});

test("a browser offers a password of its own where a person sets a new one", () => {
  render(
    <Form label="Your password" send={vi.fn()} alwaysThere>
      <Password label="New password" which="new" value="" change={vi.fn()} />
    </Form>,
  );
  const field = screen.getByLabelText<HTMLInputElement>("New password");
  expect(field.autocomplete).toBe("new-password");
  expect(field.hasAttribute("aria-describedby")).toBe(false);
});
