import type { ChatAge, ChatPage } from "../api/types";
import { useState } from "react";
import type { ReactNode } from "react";

import { Picks, SearchField } from "../blocks/Filters";
import { ButtonLink, Link } from "../blocks/Link";
import { LongList, useSoFar } from "../blocks/LongList";
import { None, Page, Section, Sheet, Tools } from "../blocks/Page";
import { PageHead } from "../blocks/PageHead";
import { Row, Rows } from "../blocks/Rows";
import { dayBegan, useChatPage } from "../live/chats";
import type { ChatFilter } from "../live/chats";
import { CHATS, NEW_CHAT, OVERVIEW, chatAddress } from "./address";
import { Time } from "./Time";

/** How many chats the overview shows. The page of the chats shows all. */
const ON_OVERVIEW = 6;

type Age = "all" | ChatAge;

/** What a person picked to narrow the chats, and the fields to pick it with. */
function useFilters(): { filter: ChatFilter; fields: (page: ChatPage) => ReactNode } {
  const [words, setWords] = useState("");
  const [age, setAge] = useState<Age>("all");
  // The day stays the one in which the page opened.
  const [began] = useState(dayBegan);
  return {
    filter: { age: age === "all" ? null : age, title: words.trim(), dayBegan: began },
    fields: ({ by_age: counts }) => (
      <>
        <SearchField label="Find a chat" words={words} change={setWords} />
        <Picks
          label="Newest text"
          choices={[
            { value: "all", label: "All", count: counts.every },
            { value: "today", label: "Today", count: counts.today },
            { value: "week", label: "Last 7 days", count: counts.week },
            { value: "older", label: "Older", count: counts.older },
          ]}
          picked={age}
          pick={setAge}
        />
      </>
    ),
  };
}

/** The page with every chat, the one with the newest text first. */
export function ChatList() {
  const { filter, fields } = useFilters();
  const soFar = useSoFar({ filter: JSON.stringify(filter) });
  const { data: page, unknown } = useChatPage(filter, soFar.most);
  return (
    <Page>
      <PageHead
        steps={[{ label: "Overview", address: OVERVIEW }, { label: "Chats" }]}
        title="Chats"
        lead="A chat is a talk with one agent, without a project."
      >
        {page !== null && (
          <ButtonLink main href={NEW_CHAT}>
            New chat
          </ButtonLink>
        )}
      </PageHead>
      {page !== null && <Tools>{fields(page)}</Tools>}
      <Sheet>
        {unknown && (
          <p className="alone" role="alert">
            The server knows no chats. It can be older than this page.
          </p>
        )}
        {page !== null && (
          <Section title="Chats" bare>
            {page.chats.length === 0 && <None>{wordsWithout(page, filter)}</None>}
            {page.chats.length > 0 && (
              <LongList
                soFar={soFar}
                shown={page.chats.length}
                of={page.by_age[filter.age ?? "every"]}
              >
                <ChatRows page={page} />
              </LongList>
            )}
          </Section>
        )}
      </Sheet>
    </Page>
  );
}

/**
 * The newest chats on the overview, with the same filters. A server that knows no chats
 * leaves the part out.
 */
export function RecentChats() {
  const { filter, fields } = useFilters();
  const { data: page } = useChatPage(filter, ON_OVERVIEW);
  if (page === null) return null;
  // Without a chat there is nothing to filter.
  const some = filter.title !== "" || page.by_age.every > 0;
  return (
    <Section
      title="Recent chats"
      tools={
        some && (
          <>
            {fields(page)}
            <Link href={CHATS}>All chats</Link>
          </>
        )
      }
    >
      {page.chats.length === 0 && <None>{wordsWithout(page, filter)}</None>}
      {page.chats.length > 0 && (
        <ChatRows page={{ ...page, chats: page.chats.slice(0, ON_OVERVIEW) }} />
      )}
    </Section>
  );
}

function ChatRows({ page }: { page: ChatPage }) {
  return (
    <Rows label="Chats" plain>
      {page.chats.map((chat) => (
        <Row
          key={chat.id}
          href={chatAddress(chat.id)}
          title={chat.title}
          when={<Time value={chat.last_text_at} />}
        />
      ))}
    </Rows>
  );
}

/** What a list says in place of its rows. */
function wordsWithout(page: ChatPage, filter: ChatFilter): string {
  if (filter.title === "" && page.by_age.every === 0) return "There is no chat yet.";
  return "No chat fits.";
}
