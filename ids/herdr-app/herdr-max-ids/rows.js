// The rows the ids popup lists. No imports, so Node can test it.

/**
 * [label, value, note] for each id of the focused pane that has a value.
 * `focus` is `focused()`, `spaces` is `spaces()`, `panes` is `panes()`.
 * `terminal` is the herdr-core address that `hc` takes (`t7`, or `machine/t7` when remote).
 */
export function idRows(focus, spaces, panes) {
  if (!focus) return [];
  const space = spaces.find((s) => s.id === focus.space);
  const tab = space?.tabs.find((t) => t.id === focus.tab);
  const pane = panes.find((p) => p.pane === focus.pane);
  const agent = pane?.program?.agent ? pane.app ?? pane.program.name : null;
  return [
    ["space", focus.space, space?.name],
    ["tab", focus.tab, tab?.name],
    ["pane", focus.pane],
    ["terminal", focus.terminal],
    ["agent", agent],
    ["status", pane?.status],
    ["cwd", focus.cwd ?? pane?.cwd],
  ].filter(([, value]) => value);
}

/** Every row as `label=value`, space-separated: the `a` (all) copy. */
export function allLine(rows) {
  return rows.map(([label, value]) => `${label}=${value}`).join(" ");
}

const TERMINAL_ADDRESS = /^([^\s/]+\/)?t[0-9a-z]+$/;

/**
 * The [command, args] pairs that show `id`: a space, tab, pane or terminal id, also as
 * a copied `label=value`. Shows the owning space and tab first, then focuses the pane.
 * A terminal address with no pane is peeked. [] when nothing matches.
 */
export function goCommands(id, spaces, panes) {
  const wanted = id.trim().replace(/^[a-z]+=/, "");
  if (!wanted) return [];
  const showTab = (tabId) => {
    const space = spaces.find((s) => s.tabs.some((t) => t.id === tabId));
    return space ? [["space.select", { id: space.id }], ["tab.select", { id: tabId }]] : [];
  };

  if (spaces.some((s) => s.id === wanted)) return [["space.select", { id: wanted }]];
  if (spaces.some((s) => s.tabs.some((t) => t.id === wanted))) return showTab(wanted);
  const pane = panes.find((p) => p.pane === wanted || p.terminal === wanted);
  if (pane) {
    const focus = pane.pane === wanted ? { pane: wanted } : { terminal: wanted };
    return [...showTab(pane.tab), ["pane.focus", focus]];
  }
  if (TERMINAL_ADDRESS.test(wanted)) return [["terminal.peek", { terminal: wanted }]];
  return [];
}
