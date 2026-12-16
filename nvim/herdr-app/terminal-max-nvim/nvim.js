// Opens a file link in the clicked space's Neovim. Shared by link.js and the ask popup.

import { exec, hc, notify, panes, run, spaces } from "herdr";
import { FIND_SOCKET, editorPanes, nvimArgv, openKeys } from "./open.js";

/** Sends the file to the space's first Neovim, else starts one in a new "editor" tab.
 *  "pass" when the space is gone. */
export async function openInNvim({ link, source }) {
  const space = spaces().find((s) => s.id === source.space);
  if (!space) return "pass";

  const editor = await findEditor(space);
  if (editor) {
    const sent = await exec("nvim", ["--server", editor.socket, "--remote-send", openKeys(link)]);
    if (sent.code === 0) {
      run("pane.focus", { terminal: editor.terminal });
      return "handled";
    }
    notify({ title: "terminal-max-nvim", body: sent.stderr.trim() || "Neovim did not accept the file", level: "warning" });
  }

  run("tab.new", {
    space: space.id,
    name: "editor",
    folder: space.folder || source.cwd || undefined,
    argv: nvimArgv(link),
  });
  return "handled";
}

async function findEditor(space) {
  for (const pane of editorPanes(space, panes())) {
    const info = await hc(["get", pane.terminal, "--json"]);
    if (info.code !== 0) continue;
    const pid = JSON.parse(info.stdout).foreground?.pid;
    if (!pid) continue;
    const found = await exec("sh", ["-c", FIND_SOCKET, "sh", String(pid)]);
    if (found.code === 0) return { terminal: pane.terminal, socket: found.stdout.trim() };
  }
  return null;
}
