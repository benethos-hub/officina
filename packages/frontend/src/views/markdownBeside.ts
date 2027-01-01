// Runs in a worker of the browser, beside the page. It gets a text and answers with its tree.

import { treeOf } from "./markdownTree";

addEventListener("message", ({ data }: MessageEvent<string>) => {
  postMessage(treeOf(data));
});
