import { useSyncExternalStore } from "react";

import { ChangesProvider } from "./live/changes";
import { RUNS, pageOf } from "./views/address";
import type { Page } from "./views/address";
import { RunList } from "./views/RunList";
import { RunView } from "./views/RunView";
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
  const address = hash === "" || hash === "#/" ? RUNS : hash;
  return (
    <ChangesProvider>
      <div className="frame">
        <SideBar address={address} />
        {/* The key begins each page anew, at its top. */}
        <main key={address}>{show(pageOf(address))}</main>
      </div>
    </ChangesProvider>
  );
}

function show(page: Page) {
  switch (page.name) {
    case "runs":
      return <RunList />;
    case "run":
      return <RunView runId={page.id} />;
    default:
      return <p role="alert">There is no page with this address.</p>;
  }
}
