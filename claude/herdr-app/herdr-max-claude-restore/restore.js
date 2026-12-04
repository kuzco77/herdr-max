// Which tabs get their Claude session back, and the command typed into each. No imports,
// so Node can test it.

const ALIASES = ["claude", "clj", "cls", "cld"];

function runsClaude(pane) {
  return pane.app === "claude-code" || pane.program?.key === "claude";
}

/**
 * Named tabs on this computer whose Claude is gone: no pane runs Claude and one pane
 * runs a shell to type into. A name that a live Claude tab still uses is skipped, so a
 * running session is never opened twice; of tabs sharing a name, `preferTab` (the focused
 * tab) wins, else the first one.
 * @returns {{ tab: string, name: string, space: string, terminal: string }[]}
 */
export function candidateTabs(spaces, panes, preferTab = null) {
  const byTab = new Map();
  for (const pane of panes) {
    if (!byTab.has(pane.tab)) byTab.set(pane.tab, []);
    byTab.get(pane.tab).push(pane);
  }
  const tabs = spaces
    .filter((space) => space.machine === null)
    .flatMap((space) => space.tabs.filter((tab) => tab.named).map((tab) => ({ space, tab, panes: byTab.get(tab.id) ?? [] })));

  const live = new Set(tabs.filter((t) => t.panes.some(runsClaude)).map((t) => t.tab.name.trim()));
  const seen = new Set();
  const out = [];
  const ordered = [...tabs.filter((t) => t.tab.id === preferTab), ...tabs.filter((t) => t.tab.id !== preferTab)];
  for (const { space, tab, panes: tabPanes } of ordered) {
    const name = tab.name.trim();
    if (!name || live.has(name) || seen.has(name)) continue;
    const shell = tabPanes.find((p) => p.terminal && p.program?.shell);
    if (!shell) continue;
    seen.add(name);
    out.push({ tab: tab.id, name, space: space.name, terminal: shell.terminal });
  }
  const order = tabs.map((t) => t.tab.id);
  return out.sort((a, b) => order.indexOf(a.tab) - order.indexOf(b.tab));
}

/** Candidates that sessions.py found a session for, with that session attached. */
export function restorable(candidates, found) {
  return candidates
    .filter((c) => Object.hasOwn(found, c.name) && ALIASES.includes(found[c.name].alias))
    .map((c) => ({ ...c, ...found[c.name] }));
}

function shellQuote(text) {
  return `'${text.replaceAll("'", `'\\''`)}'`;
}

/** Typed into the tab's shell: go to the session's folder, resume it as its account. */
export function resumeCommand({ alias, session, cwd }) {
  return `cd ${shellQuote(cwd)} && ${alias} --resume ${shellQuote(session)}`;
}
