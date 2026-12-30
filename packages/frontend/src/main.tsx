import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

// The base rules come first, so that the rules of a building block count more.
import "./style.css";
import { App } from "./App";
import { showIcon } from "./brand";
import { applyColours } from "./views/colours";
import { Entrance } from "./views/Entrance";

applyColours();
showIcon();
const root = document.getElementById("root");
if (root === null) throw new Error("The page has no element for the interface.");
createRoot(root).render(
  <StrictMode>
    <Entrance>
      <App />
    </Entrance>
  </StrictMode>,
);
