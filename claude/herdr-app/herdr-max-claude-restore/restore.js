// Which tabs get their Claude session back, and the command typed into each. No imports,
// so Node can test it.

const ALIASES = ["claude", "clj", "cls", "cld"];

function runsClaude(pane) {
  return pane.app === "claude-code" || pane.program?.key === "claude";
}

/**
 * Named tabs whose Claude is gone: no pane runs Claude and one pane runs a shell to type
 * into. Sessions live on each machine, so names are compared per machine (null: this
 * computer). A name that a live Claude tab on the same machine still uses is skipped, so
 * a running session is never opened twice; of tabs sharing a name, `preferTab` (the
 * focused tab) wins, else the first one.
 * @returns {{ tab: string, name: string, space: string, machine: string | null, terminal: string }[]}
 */
export function candidateTabs(spaces, panes, preferTab = null) {
  const byTab = new Map();
  for (const pane of panes) {
    if (!byTab.has(pane.tab)) byTab.set(pane.tab, []);
    byTab.get(pane.tab).push(pane);
  }
  const tabs = spaces.flatMap((space) => space.tabs.filter((tab) => tab.named).map((tab) => ({ space, tab, panes: byTab.get(tab.id) ?? [] })));

  const key = (t) => `${t.space.machine ?? ""}\n${t.tab.name.trim()}`;
  const live = new Set(tabs.filter((t) => t.panes.some(runsClaude)).map(key));
  const seen = new Set();
  const out = [];
  const ordered = [...tabs.filter((t) => t.tab.id === preferTab), ...tabs.filter((t) => t.tab.id !== preferTab)];
  for (const t of ordered) {
    const name = t.tab.name.trim();
    if (!name || live.has(key(t)) || seen.has(key(t))) continue;
    const shell = t.panes.find((p) => p.terminal && p.program?.shell);
    if (!shell) continue;
    seen.add(key(t));
    out.push({ tab: t.tab.id, name, space: t.space.name, machine: t.space.machine, terminal: shell.terminal });
  }
  const order = tabs.map((t) => t.tab.id);
  return out.sort((a, b) => order.indexOf(a.tab) - order.indexOf(b.tab));
}

/** Candidates grouped by machine, for one sessions.py run on each. */
export function byMachine(candidates) {
  const groups = new Map();
  for (const c of candidates) {
    if (!groups.has(c.machine)) groups.set(c.machine, []);
    groups.get(c.machine).push(c);
  }
  return groups;
}

/** Candidates of one machine that its sessions.py found a session for, with that session attached. */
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
