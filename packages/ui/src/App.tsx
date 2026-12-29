import { useSyncExternalStore } from "react";

import { RunList } from "./views/RunList";
import { RunView } from "./views/RunView";

function onAddressChange(changed: () => void) {
  window.addEventListener("hashchange", changed);
  return () => {
    window.removeEventListener("hashchange", changed);
  };
}

export function App() {
  const hash = useSyncExternalStore(onAddressChange, () => window.location.hash);
  const runId = /^#\/runs\/([\w-]+)$/.exec(hash)?.[1];
  return (
    <main>
      <h1>agent-xt</h1>
      {/* The key gives each run a view of its own. */}
      {runId === undefined ? <RunList /> : <RunView key={runId} runId={runId} />}
    </main>
  );
}
