// Ctrl/Cmd-clicked file links follow the layout's "Open file links in" option:
// Neovim opens them in the clicked terminal's space (see nvim.js), "System default"
// passes them to Herdr's usual opener, "Ask each time" shows a popup offering both.
// Links from remote terminals and URLs pass to the next handler.

import { layoutOptions, openOverlay } from "herdr";
import { openInNvim } from "./nvim.js";
import { fileLinksMode } from "./open.js";

export async function handleLink(click) {
  const { link, source } = click;
  if (link.kind !== "file" || !link.path || source.machine || !source.space) return "pass";
  const mode = fileLinksMode(layoutOptions());
  if (mode === "system") return "pass";
  if (mode === "ask") {
    openOverlay({ mod: "terminal-max-nvim", kind: "popup", props: { link, source } });
    return "handled";
  }
  return openInNvim(click);
}
