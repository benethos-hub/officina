import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { Area, Check, FilePick, Form, Group, Input, Select } from "./Form";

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
      <Check label="The system makes the repository" checked={false} change={change} />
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
  fireEvent.click(screen.getByLabelText("The system makes the repository"));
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
