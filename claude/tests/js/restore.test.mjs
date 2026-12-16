import { test } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { byMachine, candidateTabs, restorable, resumeCommand } from "../../herdr-app/terminal-max-claude-restore/restore.js";

const shell = { key: "shell", shell: true };
const nvim = { key: "nvim", shell: false };
const claude = { key: "claude", shell: false };

function space(name, tabs, machine = null) {
  return { id: `sp-${name}`, name, machine, tabs };
}

function tab(id, name, named = true) {
  return { id, name, named };
}

function pane(tabId, terminal, program, app = null) {
  return { pane: `p-${terminal}`, tab: tabId, terminal, program, app };
}

test("picks named tabs whose shell is idle", () => {
  const spaces = [space("api", [tab("t1", "fix login"), tab("t2", "2", false)])];
  const panes = [pane("t1", "t10", nvim), pane("t1", "t11", shell), pane("t2", "t20", shell)];
  assert.deepEqual(candidateTabs(spaces, panes), [{ tab: "t1", name: "fix login", space: "api", machine: null, terminal: "t11" }]);
});

test("skips tabs still running Claude and every tab sharing their name", () => {
  const spaces = [space("a", [tab("t1", "x"), tab("t2", "x"), tab("t3", "y")])];
  const panes = [
    pane("t1", "t10", claude, "claude-code"),
    pane("t2", "t20", shell),
    pane("t3", "t30", { key: "agent", shell: false }, "claude-code"),
  ];
  assert.deepEqual(candidateTabs(spaces, panes), []);
});

test("first tab wins a shared name; tabs without a shell are left alone", () => {
  const spaces = [space("a", [tab("t1", "x"), tab("t2", "x"), tab("t3", "no shell")])];
  const panes = [pane("t1", "t10", shell), pane("t2", "t20", shell), pane("t3", "t30", nvim)];
  assert.deepEqual(candidateTabs(spaces, panes).map((c) => c.terminal), ["t10"]);
});

test("remote tabs are candidates; names only clash on the same machine", () => {
  const spaces = [
    space("local", [tab("l1", "x"), tab("l2", "y")]),
    space("sp-agent", [tab("vps/r1", "x"), tab("vps/r2", "y"), tab("vps/r3", "update the flow")], "vps"),
  ];
  const panes = [
    pane("l1", "t10", claude, "claude-code"),
    pane("l2", "t20", shell),
    pane("vps/r1", "vps/t1", shell),
    pane("vps/r2", "vps/t2", shell),
    pane("vps/r3", "vps/t3", shell),
  ];
  assert.deepEqual(
    candidateTabs(spaces, panes, "vps/r3").map((c) => [c.machine, c.name, c.terminal]),
    [[null, "y", "t20"], ["vps", "x", "vps/t1"], ["vps", "y", "vps/t2"], ["vps", "update the flow", "vps/t3"]],
  );
});

test("byMachine groups candidates for one lookup per machine", () => {
  const c = (machine, name) => ({ tab: name, name, space: "s", machine, terminal: name });
  const groups = byMachine([c(null, "a"), c("vps", "b"), c(null, "d")]);
  assert.deepEqual([...groups.keys()], [null, "vps"]);
  assert.deepEqual(groups.get(null).map((x) => x.name), ["a", "d"]);
});

test("the focused tab wins a shared name; the list keeps tab order", () => {
  const spaces = [space("a", [tab("t0", "first"), tab("t1", "x"), tab("t2", "x")])];
  const panes = [pane("t0", "t00", shell), pane("t1", "t10", shell), pane("t2", "t20", shell)];
  assert.deepEqual(candidateTabs(spaces, panes, "t2").map((c) => c.terminal), ["t00", "t20"]);
});

test("restorable keeps only found sessions with a known alias", () => {
  const candidates = [
    { tab: "t1", name: "a", space: "s", terminal: "t10" },
    { tab: "t2", name: "b", space: "s", terminal: "t20" },
    { tab: "t3", name: "c", space: "s", terminal: "t30" },
  ];
  const found = {
    a: { alias: "cls", session: "id-a", cwd: "/x" },
    c: { alias: "rm -rf ~;", session: "id-c", cwd: "/x" },
  };
  assert.deepEqual(restorable(candidates, found), [{ ...candidates[0], alias: "cls", session: "id-a", cwd: "/x" }]);
});

test("resume command quotes the folder and session for the shell", () => {
  const cwd = `/tmp/it's $(echo no)`;
  const command = resumeCommand({ alias: "clj", session: "abc-123", cwd });
  assert.equal(command, `cd '/tmp/it'\\''s $(echo no)' && clj --resume 'abc-123'`);
  const script = command.replace(/^cd /, "printf '%s\\n' ").replace(" && clj --resume ", " ");
  const out = execFileSync("zsh", ["-fc", script], { encoding: "utf8" });
  assert.equal(out, `${cwd}\nabc-123\n`);
});
