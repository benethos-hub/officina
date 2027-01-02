import { useEffect, useEffectEvent, useState } from "react";

import { Chip } from "../blocks/Chip";
import { Loading } from "../blocks/Loading";
import { None } from "../blocks/Page";
import { Hit, HitGroup, Hits, Palette, PaletteField } from "../blocks/Palette";
import { useFound } from "../live/search";
import { chatAddress, projectAddress, threadAddress } from "./address";
import { useChoiceOf } from "./persons";

/** Open the search with Ctrl and K, on a Mac with the command key and K. */
export function useSearchKeys(open: () => void) {
  const onKeys = useEffectEvent(open);
  useEffect(() => {
    function onKey(pressed: KeyboardEvent) {
      if (pressed.key.toLowerCase() !== "k") return;
      if (!pressed.ctrlKey && !pressed.metaKey) return;
      // Some browsers have a use of their own for these keys.
      pressed.preventDefault();
      onKeys();
    }

    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
    };
  }, []);
}

/** The search over all projects, threads and chats, in a small window above the page. */
export function Search({ close }: { close: () => void }) {
  const [words, setWords] = useState("");
  const text = words.trim();
  return (
    <Palette label="Search" close={close}>
      <PaletteField
        label="Search"
        placeholder="Find a project, a thread or a chat"
        words={words}
        change={setWords}
      />
      {/* An empty text finds nothing, so the server is not asked. */}
      {text !== "" && <FoundFor text={text} pick={close} />}
      <p className="hint">
        The search finds names, titles and descriptions. It does not read tasks or what an
        agent wrote.
      </p>
    </Palette>
  );
}

const MORE = "More fit. A longer text narrows them.";

function FoundFor({ text, pick }: { text: string; pick: () => void }) {
  const { data: found, unknown } = useFound(text);
  const choice = useChoiceOf();
  if (unknown) return <Loading unknown />;
  if (found === null) return null;
  const { projects, threads, chats } = found;
  const all = projects.hits.length + threads.hits.length + chats.hits.length;
  return (
    <Hits>
      {all === 0 && <None>Nothing fits.</None>}
      {projects.hits.length > 0 && (
        <HitGroup title="Projects" below={projects.more ? MORE : undefined}>
          {projects.hits.map((hit) => (
            <Hit
              key={hit.id}
              href={projectAddress(hit.id)}
              icon="folder"
              title={choice(hit.id, hit.name)}
              about={hit.description === "" ? undefined : hit.description}
              beside={hit.archived && <Chip look="idle">archived</Chip>}
              pick={pick}
            />
          ))}
        </HitGroup>
      )}
      {threads.hits.length > 0 && (
        <HitGroup title="Threads" below={threads.more ? MORE : undefined}>
          {threads.hits.map((hit) => (
            <Hit
              key={hit.id}
              href={threadAddress(hit.id)}
              icon="threads"
              title={hit.title}
              beside={
                <>
                  <small>{choice(hit.project_id, hit.project)}</small>
                  {hit.archived && <Chip look="idle">archived</Chip>}
                  {!hit.archived && hit.state === "closed" && (
                    <Chip look="idle">closed</Chip>
                  )}
                </>
              }
              pick={pick}
            />
          ))}
        </HitGroup>
      )}
      {chats.hits.length > 0 && (
        <HitGroup title="Chats" below={chats.more ? MORE : undefined}>
          {chats.hits.map((hit) => (
            <Hit
              key={hit.id}
              href={chatAddress(hit.id)}
              icon="chat"
              title={hit.title}
              pick={pick}
            />
          ))}
        </HitGroup>
      )}
    </Hits>
  );
}
