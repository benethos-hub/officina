import { useEffect, useState } from "react";

import type { Chat, RunOfThread } from "../api/types";
import { Button } from "../blocks/Button";
import { History, Pinned, Talk } from "../blocks/History";
import { LongList, useSoFar } from "../blocks/LongList";
import { None, Page } from "../blocks/Page";
import { PageHead } from "../blocks/PageHead";
import { TextField } from "../blocks/TextField";
import { MAX_TEXT, beginChat, useChat, writeInChat } from "../live/chats";
import { useThread } from "../live/threads";
import { AccessTo, May, MayDoAll, OnlyReading } from "./access";
import { CHATS, OVERVIEW, chatAddress, threadAddress } from "./address";
import { ChatTurn, Folded } from "./ChatTurn";
import { fromHere } from "./fromHere";
import { useFilesOfText } from "./heldFiles";
import { MoveChat } from "./MoveChat";
import { useNextText } from "./nextText";
import { RenameChat } from "./RenameChat";
import { useSending } from "./sending";
import { ShareChat } from "./ShareChat";
import { Unknown } from "./Unknown";
import { useWhoseChat } from "./whoseChat";

/** A chat: a talk with one agent, without a project. Without an id it has no text yet. */
export function ChatView({ chatId }: { chatId: string | null }) {
  const [stand, setStand] = useState(0);
  const { data: chat, unknown } = useChat(chatId, stand);
  const [asked, setAsked] = useState<"rename" | "move" | "share" | null>(null);
  // The chat is on its way into a project, or the page says what went wrong with that.
  const [moves, setMoves] = useState(false);
  const [text, setText, addToText] = useNextText();
  const whoseChat = useWhoseChat();
  // The form that moves the chat says itself how that ended. Until then the chat stays as
  // it was, though the server does not know it any more.
  const stays = chat !== null && asked === "move" && moves;
  if (chatId !== null && unknown && !stays) return <Gone id={chatId} />;
  if (chatId !== null && chat === null) return null;
  const title = chat?.title ?? "New chat";
  const whose = chat === null ? undefined : whoseChat(chat);
  const page = (
    <Page>
      <PageHead
        steps={[
          { label: "Overview", address: OVERVIEW },
          { label: "Chats", address: CHATS },
          { label: title },
        ]}
        title={title}
        lead={whose === undefined ? undefined : `${whose}.`}
      >
        {chat !== null && (
          <May act="own">
            <Button
              aria-expanded={asked === "rename"}
              onClick={() => {
                setAsked(asked === "rename" ? null : "rename");
              }}
            >
              Rename
            </Button>
            <Button
              aria-expanded={asked === "share"}
              onClick={() => {
                setAsked(asked === "share" ? null : "share");
              }}
            >
              Share
            </Button>
            <Button
              aria-expanded={asked === "move"}
              onClick={() => {
                setAsked(asked === "move" ? null : "move");
                setMoves(false);
              }}
            >
              Continue in a project
            </Button>
          </May>
        )}
      </PageHead>
      <Talk>
        <History label="The talk">
          {chat === null ? (
            <None>Nothing was said yet. The first line of your text is the title.</None>
          ) : (
            <Turns runs={chat.runs} offer={addToText} />
          )}
        </History>
        {chat !== null && asked === "rename" && (
          <Pinned label="Rename the chat">
            <RenameChat
              chat={chat}
              done={(changed) => {
                setAsked(null);
                if (changed) setStand(stand + 1);
              }}
            />
          </Pinned>
        )}
        {chat !== null && asked === "share" && (
          <May act="own">
            <Pinned label="Share the chat">
              <ShareChat
                chatId={chat.id}
                close={() => {
                  setAsked(null);
                }}
              />
            </Pinned>
          </May>
        )}
        {chat !== null && asked === "move" && (
          <Pinned label="Continue in a project">
            <MoveChat
              chat={chat}
              moves={setMoves}
              cancel={() => {
                setAsked(null);
                setMoves(false);
              }}
            />
          </Pinned>
        )}
        <May act="operate" otherwise={<OnlyReading />}>
          <ToAgent chat={chat} text={text} setText={setText} />
        </May>
      </Talk>
    </Page>
  );
  // A chat that begins with this text is nobody's yet.
  if (chat === null) return <MayDoAll>{page}</MayDoAll>;
  return <AccessTo at={chat}>{page}</AccessTo>;
}

interface TurnsProps {
  runs: RunOfThread[];
  /** Put a text into the field. */
  offer: (text: string) => void;
}

/**
 * The texts and the answers, the newest at the end. A run that summed up the older part
 * of the talk is no text. It shows as a mark behind the last run that it summed up.
 */
function Turns({ runs, offer }: TurnsProps) {
  const texts = runs.filter((run) => run.folds_to == null);
  const soFar = useSoFar({ all: texts.length });
  const shown = texts.slice(-soFar.most);
  const marks = new Map<number, RunOfThread>();
  for (const run of runs) {
    if (run.folds_to != null && run.state === "finished" && run.conversation != null) {
      marks.set(run.folds_to, run);
    }
  }
  return (
    <LongList soFar={soFar} shown={shown.length} of={texts.length} upwards>
      {shown.map((run) => {
        const mark = marks.get(run.place);
        return [
          <ChatTurn key={run.id} run={run} offer={offer} />,
          mark !== undefined && <Folded key={mark.id} run={mark} />,
        ];
      })}
    </LongList>
  );
}

interface ToAgentProps {
  /** Null for a chat that begins with this text. */
  chat: Chat | null;
  text: string;
  setText: (text: string) => void;
}

/** The field for the next text. The first one begins the chat. */
function ToAgent({ chat, text, setText }: ToAgentProps) {
  const { sending, failed, send } = useSending();
  const files = useFilesOfText();

  function enter() {
    const go = fromHere();
    void send(async () => {
      if (chat === null) {
        const id = await beginChat(text, files.ids);
        // The way back leads past the empty chat.
        go(chatAddress(id), "replace");
        return;
      }
      await writeInChat(chat.id, text, files.ids);
      setText("");
      files.sent();
    });
  }

  return (
    <TextField
      label="Your message"
      placeholder="Ask something, or say what you need."
      text={text}
      change={setText}
      send={enter}
      button="Send"
      sending={sending}
      most={MAX_TEXT}
      hint={chat === null ? undefined : whatGoesOn(chat.runs)}
      failed={failed}
      files={files.field}
    />
  );
}

/** Why the next text has to wait, or nothing when it does not. */
function whatGoesOn(runs: RunOfThread[]): string | undefined {
  const atWork = runs.filter(
    ({ state }) => state === "opened" || state === "running" || state === "waiting",
  );
  if (atWork.length === 0) return undefined;
  return atWork.some((run) => run.folds_to != null)
    ? "The older part of the talk is summed up for the agent. A text that you send now is next."
    : "The agent still answers. A text that you send now is next.";
}

/**
 * In place of a chat that the server does not know. A chat that went into a project is a
 * thread with the same id, and its old address leads there.
 */
function Gone({ id }: { id: string }) {
  const { data: thread, unknown } = useThread(id);
  const became = thread !== null;
  useEffect(() => {
    if (became) window.location.replace(threadAddress(id));
  }, [became, id]);
  return unknown ? <Unknown what="chat" /> : null;
}
