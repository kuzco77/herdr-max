import { test } from "node:test";
import assert from "node:assert/strict";
import { folderLabel, paneName, programInk } from "../../herdr-app/terminal-max-accept/look.js";

const THEME = { foreground: "#ffffff", muted: "#aaaaaa", dim: "#888888", hover: "#222222", accent: "#3399ff", border: "#333333" };

test("folderLabel shortens the home folder and leaves others alone", () => {
  assert.equal(folderLabel("/Users/me", "/Users/me"), "~");
  assert.equal(folderLabel("/Users/me/src/app", "/Users/me"), "~/src/app");
  assert.equal(folderLabel("/Users/meow", "/Users/me"), "/Users/meow");
  assert.equal(folderLabel(null, "/Users/me"), "");
});

test("folderLabel adds the branch after the folder", () => {
  assert.equal(folderLabel("/Users/me/src/app", "/Users/me", "main"), "~/src/app · main");
  assert.equal(folderLabel("/Users/me/src/app", "/Users/me", null), "~/src/app");
});

test("paneName prefers the given pane name, then an agent or shell, then the title", () => {
  const claude = { agent: true, name: "Claude Code" };
  assert.equal(paneName({ name: "review", program: claude, title: "x", terminal: "t3" }), "review");
  assert.equal(paneName({ name: null, program: claude, title: "x", terminal: "t3" }), "Claude Code");
  assert.equal(paneName({ name: null, program: { name: "btop" }, title: "btop - cpu", terminal: "t3" }), "btop - cpu");
});

test("paneName skips a title that is only the terminal address", () => {
  const p = { name: null, program: { name: "node" }, terminal: "t16" };
  assert.equal(paneName({ ...p, title: "t16" }), "node");
  assert.equal(paneName({ ...p, title: "t99" }), "node");
  assert.equal(paneName({ name: null, program: null, title: "", terminal: "t16" }), "terminal");
});

test("programInk writes dark ink on a light program background", () => {
  const t = programInk(THEME, "#f0f0f0");
  assert.equal(t.foreground, "#000000");
  assert.equal(t.muted, "#000000");
  assert.equal(t.accent, "#000000");
  assert.equal(t.border, THEME.border);
});

test("programInk writes light ink on a dark program background", () => {
  const t = programInk(THEME, "#101820");
  assert.equal(t.foreground, "#ffffff");
  assert.equal(t.dim, "#caccce");
  assert.equal(t.blocked, "#ffffff");
});
