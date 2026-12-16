// The parts of the Neovim link handler that need no Herdr. No imports, so Node can test it.

/**
 * `sh -c FIND_SOCKET sh <pid>` prints the default server socket of the Neovim whose
 * TUI process is <pid> and exits 1 when there is none. Neovim listens on
 * $TMPDIR/nvim.$USER/<random>/nvim.<pid>.0, where <pid> is the TUI's `nvim --embed`
 * child (or the process itself when it runs without one).
 */
export const FIND_SOCKET = `
dir="\${TMPDIR:-$(getconf DARWIN_USER_TEMP_DIR)}"
for p in "$1" $(pgrep -P "$1"); do
  for s in "\${dir%/}/nvim.$USER/"*"/nvim.$p.0"; do
    [ -S "$s" ] && { echo "$s"; exit 0; }
  done
done
exit 1`;

/** Where the layout's `file_links` option (Settings > Look) sends file links: "nvim",
 *  "system" (Herdr's usual opener) or "ask" (a popup offers both). Neovim when unset. */
export function fileLinksMode(options) {
  return ["system", "ask"].includes(options.file_links) ? options.file_links : "nvim";
}

/** [command, args] that opens `path` with the machine's default app on `platform`. */
export function systemOpenCommand(platform, path) {
  if (platform === "macos") return ["open", [path]];
  if (platform === "windows") return ["cmd", ["/c", "start", "", path]];
  return ["xdg-open", [path]];
}

/** Terminal panes running Neovim in `space` (a `spaces()` entry), first tab first. */
export function editorPanes(space, panes) {
  const tabIndex = new Map(space.tabs.map((tab) => [tab.id, tab.index]));
  return panes
    .filter((pane) => pane.terminal && pane.program?.key === "nvim" && tabIndex.has(pane.tab))
    .sort((a, b) => tabIndex.get(a.tab) - tabIndex.get(b.tab));
}

/** Keys for `nvim --remote-send` that open `path` from any mode and put the cursor on line:column. */
export function openKeys({ path, line, column }) {
  const literal = path.replaceAll("'", "''").replaceAll("<", "<lt>");
  const jump = line ? ` | call cursor(${line},${column ?? 1}) | normal! zz` : "";
  return `<C-\\><C-N>:execute 'edit' fnameescape('${literal}')${jump}<CR>`;
}

/** argv that starts a new Neovim on `path` at line:column. */
export function nvimArgv({ path, line, column }) {
  return ["nvim", ...(line ? [`+call cursor(${line},${column ?? 1})`] : []), path];
}
