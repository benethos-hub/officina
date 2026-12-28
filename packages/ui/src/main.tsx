import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { App } from "./App";

const root = document.getElementById("root");
if (root === null) throw new Error("The page has no element for the interface.");
createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
