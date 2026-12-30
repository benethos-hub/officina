import { useState } from "react";

import type { Settings } from "../api/ahead";
import { Page, Section, Sheet } from "../blocks/Page";
import { PageHead } from "../blocks/PageHead";
import { useStateOfServer } from "../live/server";
import { keepSettings, useSettings } from "../live/settings";
import { OVERVIEW } from "./address";
import { AnswerLanguage } from "./AnswerLanguage";
import { NewProjectValues } from "./NewProjectValues";
import { StandingOfServer } from "./StandingOfServer";
import { WhatServerRead } from "./WhatServerRead";
import { WorkersOfServer } from "./WorkersOfServer";
import { WritingRules } from "./WritingRules";

/** The page with what holds for every project and every chat. */
export function AllSettings() {
  const [stand, setStand] = useState(0);
  const { data: settings, unknown } = useSettings(stand);
  // A server of an earlier version says nothing of itself. The parts are left out then.
  const { data: state } = useStateOfServer();

  async function keep(change: Partial<Settings>) {
    if (settings === null) return;
    await keepSettings({ ...settings, ...change });
    setStand(stand + 1);
  }

  return (
    <Page>
      <PageHead
        steps={[{ label: "Overview", address: OVERVIEW }, { label: "Settings" }]}
        title="Settings for all projects"
        lead="They hold for every project and every chat, and for everyone who uses this server."
      />
      <Sheet slim>
        {unknown && (
          <p className="alone" role="alert">
            The server knows no settings for all projects. It can be older than this page.
          </p>
        )}
        {settings !== null && (
          <Section title="What the agents are told">
            <WritingRules rules={settings.writing_rules} keep={keep} />
            <AnswerLanguage language={settings.answer_language} keep={keep} />
          </Section>
        )}
        {settings?.new_project !== undefined && (
          <Section title="What a new project begins with">
            <NewProjectValues values={settings.new_project} keep={keep} />
          </Section>
        )}
        {state !== null && (
          <>
            <Section title="Workers">
              <WorkersOfServer state={state} />
            </Section>
            <Section title="Server">
              <StandingOfServer state={state} />
            </Section>
          </>
        )}
        <WhatServerRead />
      </Sheet>
    </Page>
  );
}
