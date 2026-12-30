import { useSyncExternalStore } from "react";
import type { ReactNode } from "react";

import { Page as PageOf, Sheet } from "./blocks/Page";
import { WayPast } from "./blocks/Unseen";
import { noteWayOn } from "./blocks/wayOn";
import { ChangesProvider } from "./live/changes";
import { OVERVIEW, pageOf } from "./views/address";
import type { Page } from "./views/address";
import { useProjectOfPage } from "./views/chosen";
import { AllSettings } from "./views/AllSettings";
import { AttachmentsView } from "./views/AttachmentsView";
import { ChatList } from "./views/Chats";
import { ChatView } from "./views/ChatView";
import { ConsoleView } from "./views/ConsoleView";
import { InstructionsView } from "./views/InstructionsView";
import { MemoryView } from "./views/MemoryView";
import { Overview } from "./views/Overview";
import { ProfileView } from "./views/ProfileView";
import { ResultsView } from "./views/ResultsView";
import { RunList } from "./views/RunList";
import { RunView } from "./views/RunView";
import { SettingsView } from "./views/SettingsView";
import { SkillsView } from "./views/SkillsView";
import { SignInsView } from "./views/SignInsView";
import { ThreadList } from "./views/ThreadList";
import { ThreadView } from "./views/ThreadView";
import { UsersView } from "./views/UsersView";
import { UserView } from "./views/UserView";
import { WaitingList } from "./views/WaitingList";
import { Working } from "./views/Working";
import { SideBar } from "./views/SideBar";

function onAddressChange(changed: () => void) {
  let before = window.location.hash;
  function onChange() {
    // The event of an address that was there before the page can come late.
    if (window.location.hash === before) return;
    before = window.location.hash;
    noteWayOn();
    changed();
  }
  window.addEventListener("hashchange", onChange);
  return () => {
    window.removeEventListener("hashchange", onChange);
  };
}

/** The frame of every page: the bar at the side and the page itself. */
export function App() {
  const hash = useSyncExternalStore(onAddressChange, () => window.location.hash);
  const address = hash === "" || hash === "#/" ? OVERVIEW : hash;
  const page = pageOf(address);
  return (
    <ChangesProvider>
      <div className="frame">
        <WayPast
          go={() => {
            document.querySelector<HTMLElement>("main h1")?.focus();
          }}
        >
          Go to the page
        </WayPast>
        <SideBar page={page} />
        {/* The key begins each page anew, at its top. */}
        <main key={keyOf(page, address)}>{show(page)}</main>
      </div>
    </ChangesProvider>
  );
}

/** A page that only shows another part of itself stays, with what a person wrote in it. */
function keyOf(page: Page, address: string): string {
  switch (page.name) {
    // A run and a thread open another point, and the attachments show another kind.
    case "run":
    case "thread":
    case "attachments":
      return `${page.name} ${page.id}`;
    default:
      return address;
  }
}

function show(page: Page) {
  switch (page.name) {
    case "overview":
    case "entering":
      return <Overview entering={page.name === "entering"} />;
    case "waiting":
      return <WaitingList />;
    case "working":
      return <Working />;
    case "console":
      return (
        <OfProject id={page.id}>
          <ConsoleView projectId={page.id} />
        </OfProject>
      );
    case "threads":
      return (
        <OfProject id={page.id}>
          <ThreadList projectId={page.id} outside={page.outside === true} />
        </OfProject>
      );
    case "memory":
      return (
        <OfProject id={page.id}>
          <MemoryView
            projectId={page.id}
            entry={page.entry}
            from={page.from}
            notes={page.notes}
          />
        </OfProject>
      );
    case "attachments":
      return (
        <OfProject id={page.id}>
          <AttachmentsView projectId={page.id} part={page.part} />
        </OfProject>
      );
    case "instructions":
      return (
        <OfProject id={page.id}>
          <InstructionsView projectId={page.id} />
        </OfProject>
      );
    case "skills":
      return (
        <OfProject id={page.id}>
          <SkillsView projectId={page.id} />
        </OfProject>
      );
    case "results":
      return (
        <OfProject id={page.id}>
          <ResultsView projectId={page.id} />
        </OfProject>
      );
    case "settings":
      return (
        <OfProject id={page.id}>
          <SettingsView projectId={page.id} />
        </OfProject>
      );
    case "thread":
      return <ThreadView id={page.id} point={page.point} />;
    case "runs":
      return <RunList />;
    case "all-settings":
      return <AllSettings />;
    case "chats":
      return <ChatList />;
    case "new-chat":
      return <ChatView key="new" chatId={null} />;
    case "chat":
      return <ChatView key={page.id} chatId={page.id} />;
    case "run":
      return <RunView runId={page.id} point={page.point} />;
    case "users":
      return <UsersView />;
    case "user":
      return <UserView id={page.id} />;
    case "sign-ins":
      return <SignInsView />;
    case "profile":
      return <ProfileView />;
    default:
      return <NoPage />;
  }
}

function NoPage() {
  return (
    <PageOf>
      <Sheet slim>
        <p className="alone" role="alert">
          There is no page with this address.
        </p>
      </Sheet>
    </PageOf>
  );
}

/** A page whose address names its project. The bar then belongs to that project. */
function OfProject({ id, children }: { id: string; children: ReactNode }) {
  useProjectOfPage(id);
  return children;
}
