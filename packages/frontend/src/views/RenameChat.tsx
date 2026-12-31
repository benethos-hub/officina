import { useState } from "react";

import type { Chat } from "../api/ahead";
import { Ask } from "../blocks/Ask";
import { Button, Buttons } from "../blocks/Button";
import { Form, Input } from "../blocks/Form";
import { MAX_TITLE, renameChat } from "../live/chats";
import { useSending } from "./sending";

interface Props {
  chat: Chat;
  /** Put the form away. It says whether the title changed. */
  done: (changed: boolean) => void;
}

/** The form for a new title. A chat got its first one from its first text. */
export function RenameChat({ chat, done }: Props) {
  const [title, setTitle] = useState(chat.title);
  const { sending, failed, send } = useSending();
  const wanted = title.trim();

  function keep() {
    void send(async () => {
      await renameChat(chat.id, wanted);
      done(true);
    });
  }

  return (
    <Ask
      label="Rename the chat"
      putAway={() => {
        done(false);
      }}
    >
      <Form label="Rename the chat" send={keep}>
        <Input
          label="Title of the chat"
          value={title}
          change={setTitle}
          maxLength={MAX_TITLE}
        />
        <Buttons>
          <Button
            look="main"
            type="submit"
            disabled={sending || wanted === "" || wanted === chat.title}
          >
            Keep
          </Button>
          <Button
            onClick={() => {
              done(false);
            }}
          >
            Cancel
          </Button>
        </Buttons>
        {failed !== null && <p role="alert">{failed}</p>}
      </Form>
    </Ask>
  );
}
