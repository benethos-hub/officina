import { useSyncExternalStore } from "react";
import type { ReactNode } from "react";

import { Page as PageOf, Sheet } from "./blocks/Page";
import { ChangesProvider } from "./live/changes";
import { OVERVIEW, pageOf } from "./views/address";
import type { Page } from "./views/address";
import { useProjectOfPage } from "./views/chosen";
import { ConsoleView } from "./views/ConsoleView";
import { FilesView } from "./views/FilesView";
import { Overview } from "./views/Overview";
import { RunList } from "./views/RunList";
import { RunView } from "./views/RunView";
import { SettingsView } from "./views/SettingsView";
import { ThreadList } from "./views/ThreadList";
import { ThreadView } from "./views/ThreadView";
import { WaitingList } from "./views/WaitingList";
import { Working } from "./views/Working";
import { SideBar } from "./views/SideBar";

function onAddressChange(changed: () => void) {
  window.addEventListener("hashchange", changed);
  return () => {
    window.removeEventListener("hashchange", changed);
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
        <SideBar page={page} />
        {/* The key begins each page anew, at its top. */}
        <main key={address}>{show(page)}</main>
      </div>
    </ChangesProvider>
  );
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
    case "files":
      return (
        <OfProject id={page.id}>
          <FilesView projectId={page.id} />
        </OfProject>
      );
    case "settings":
      return (
        <OfProject id={page.id}>
          <SettingsView projectId={page.id} />
        </OfProject>
      );
    case "thread":
      return <ThreadView id={page.id} />;
    case "runs":
      return <RunList />;
    case "run":
      return <RunView runId={page.id} />;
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
