import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { App } from "./App";
import { showIcon } from "./brand";
import "./style.css";
import { applyColours } from "./views/Colours";

applyColours();
showIcon();
const root = document.getElementById("root");
if (root === null) throw new Error("The page has no element for the interface.");
createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
