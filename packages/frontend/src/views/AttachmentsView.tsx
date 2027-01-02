import { useState } from "react";

import { Button } from "../blocks/Button";
import { holds } from "../blocks/Filters";
import { Page } from "../blocks/Page";
import { Tabs } from "../blocks/Tabs";
import { useCountOfFiles } from "../live/files";
import { useProject } from "../live/projects";
import { AccessTo, May } from "./access";
import { ATTACHED, attachmentsAddress } from "./address";
import type { Attached } from "./address";
import { WORDS } from "./attached";
import { AttachedFiles } from "./AttachedFiles";
import { AttachedLinks } from "./AttachedLinks";
import { MAX_LINKS } from "./linkRule";
import { ProjectHead } from "./ProjectHead";
import { Unknown } from "./Unknown";

interface Props {
  projectId: string;
  /** The page that shows. */
  part: Attached;
}

/**
 * What a person gives a project for its agents. Files and links have a page each, and a row
 * of tabs leads from one to the other. They share the words of a search and nothing else.
 */
export function AttachmentsView({ projectId, part }: Props) {
  const { data: project, unknown } = useProject(projectId);
  const files = useCountOfFiles(projectId, "attachments", { keep: true });
  const [words, setWords] = useState("");
  // The form for a new one while it is open, with the page that it belongs to.
  const [form, setForm] = useState<{ on: Attached } | null>(null);
  if (form !== null && form.on !== part) setForm(null);
  if (unknown) return <Unknown what="project" />;
  if (project === null) return null;
  const { id, name, links } = project;
  const counts = { files: files ?? undefined, links: links.length };
  const hasRoom = { files: true, links: links.length < MAX_LINKS };
  const fitting = {
    links: links.filter((link) => holds(`${link.name} ${link.address}`, words)),
  };
  const adding = form?.on === part;
  const shared = {
    projectId: id,
    words,
    search: setWords,
    fitting: { links: fitting.links.length },
    adding,
    close: () => {
      // The answer to a form can come when another one is open. That one stays.
      setForm((now) => (now === form ? null : now));
    },
  };
  return (
    <AccessTo at={project}>
      <Page>
        <ProjectHead
          project={project}
          open="attachments"
          part={{
            name: WORDS[part].page,
            tabs: (
              <Tabs
                label={`Attachments of ${name}`}
                tabs={ATTACHED.map((one) => ({
                  label: WORDS[one].page,
                  address: attachmentsAddress(id, one),
                  icon: WORDS[one].icon,
                  count: counts[one],
                }))}
                open={attachmentsAddress(id, part)}
              />
            ),
          }}
        >
          {hasRoom[part] && (
            <May act="own">
              <Button
                look="main"
                aria-expanded={adding}
                onClick={() => {
                  setForm(adding ? null : { on: part });
                }}
              >
                Add a {WORDS[part].one}
              </Button>
            </May>
          )}
        </ProjectHead>
        {part === "files" && <AttachedFiles shared={shared} />}
        {part === "links" && (
          <AttachedLinks shared={shared} all={links} fitting={fitting.links} />
        )}
      </Page>
    </AccessTo>
  );
}
