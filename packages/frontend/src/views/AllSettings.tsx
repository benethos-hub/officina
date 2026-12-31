import { useState } from "react";

import type { KeptSettings, SettingsForAll } from "../api/types";
import { Page, Section, Sheet } from "../blocks/Page";
import { PageHead } from "../blocks/PageHead";
import { useStateOfServer } from "../live/server";
import { useUser } from "../live/session";
import { keepSettings, useSettings } from "../live/settings";
import { OVERVIEW } from "./address";
import { AnswerLanguage } from "./AnswerLanguage";
import { NewProjectValues } from "./NewProjectValues";
import { usePersons } from "./persons";
import { StandingOfServer } from "./StandingOfServer";
import { Time } from "./Time";
import { WhatServerRead } from "./WhatServerRead";
import { WorkersOfServer } from "./WorkersOfServer";
import { WritingRules } from "./WritingRules";

/** The page with what holds for every project and every chat. */
export function AllSettings() {
  const [stand, setStand] = useState(0);
  const { data: settings, unknown } = useSettings(stand);
  // A server of an earlier version says nothing of itself. The parts are left out then.
  const { data: state } = useStateOfServer();
  const user = useUser();
  // Where nobody signs in, everybody changes them.
  const mayChange = user === null || user.administrator;

  async function keep(change: Partial<SettingsForAll>) {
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
        {settings !== null && <AboutChanges settings={settings} mayChange={mayChange} />}
        {settings !== null && (
          <Section title="What the agents are told">
            <WritingRules rules={settings.writing_rules} keep={mayChange ? keep : null} />
            <AnswerLanguage
              language={settings.answer_language}
              keep={mayChange ? keep : null}
            />
          </Section>
        )}
        {settings !== null && (
          <Section title="What a new project begins with">
            <NewProjectValues values={settings.new_project} keep={mayChange ? keep : null} />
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

interface AboutProps {
  settings: KeptSettings;
  mayChange: boolean;
}

/** Who may change the settings, where the reader may not, and who changed them last. */
function AboutChanges({ settings, mayChange }: AboutProps) {
  const { inside } = usePersons();
  // A server of an earlier version says nothing about the last change.
  const at = settings.changed_at;
  if (mayChange && at == null) return null;
  return (
    <p className="alone hint">
      {!mayChange && "You can read these settings. An administrator changes them."}
      {at != null && (
        <>
          {" "}
          Changed last by {inside(settings.by_user)}, <Time value={at} />.
        </>
      )}
    </p>
  );
}
