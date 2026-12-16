// Brings back Claude in tabs whose Claude is gone (after a reboot, a crash, a quit): each
// named tab is matched to the Claude session of the same name (`claude -n`, the launcher
// at ctrl-a c names both alike), and its shell runs `cd <folder> && <alias> --resume <id>`
// with the account that owns the session. Opened from tmux-prefix (ctrl-a r).
//
// Keys: Enter or a = restore every listed tab, t = only the current tab, Esc = cancel.
// sessions.py does the lookup: the transcripts are too big for readTextFile. Sessions live
// on the machine that ran Claude, so it runs once per machine, its source passed to
// `python3 -c` so a remote needs no copy of this mod.

import { View, div } from "gpui-kit";
import { v_flex, h_flex } from "gpui-base";
import { appHome, checking, closeOverlay, exec, focused, hc, home, notify, panes, props, readTextFile, spaces, theme } from "herdr";
import { byMachine, candidateTabs, restorable, resumeCommand } from "./restore.js";

const SESSIONS = `${appHome()}/mods/terminal-max-claude-restore/sessions.py`;
const LOOKUP_MS = 60000;

export default class ClaudeRestore extends View {
  init(_props, cx) {
    this.handle = cx.focus_handle();
    this.handle.focus();
    this.current = focused()?.tab ?? null;
    this.candidates = candidateTabs(spaces(), panes(), this.current);
    this.rows = null;
    this.errors = [];
    this.busy = false;
    if (checking() || this.candidates.length === 0) {
      this.rows = [];
      return;
    }
    cx.spawn(async (cx) => {
      await this.lookup();
      cx.notify();
    });
  }

  async lookup() {
    const source = await readTextFile(SESSIONS).catch(() => null);
    if (!source) {
      this.errors = [`cannot read ${SESSIONS}`];
      this.rows = [];
      return;
    }
    const groups = [...byMachine(this.candidates)];
    const found = await Promise.all(groups.map(([machine, candidates]) => this.lookupOn(machine, candidates, source)));
    this.rows = found.flat();
  }

  async lookupOn(machine, candidates, source) {
    const where = machine ?? "this computer";
    const names = candidates.map((c) => c.name);
    const result = await exec("python3", ["-c", source, ...names], { on: machine, timeout: LOOKUP_MS })
      .catch((e) => ({ code: -1, stdout: "", stderr: String(e) }));
    if (result.code !== 0) {
      this.errors.push(`${where}: ${result.stderr.trim() || `sessions.py exited ${result.code}`}`);
      return [];
    }
    try {
      return restorable(candidates, JSON.parse(result.stdout));
    } catch (e) {
      this.errors.push(`${where}: sessions.py: ${e}`);
      return [];
    }
  }

  dismiss() {
    closeOverlay(props().overlay);
  }

  currentRow() {
    return this.rows?.find((r) => r.tab === this.current) ?? null;
  }

  restore(rows, cx) {
    if (this.busy || rows.length === 0) return;
    this.busy = true;
    cx.notify();
    cx.spawn(async () => {
      const results = await Promise.all(rows.map((row) => hc(["send", row.terminal, resumeCommand(row)]).catch((e) => ({ code: -1, stderr: String(e) }))));
      const failed = rows.filter((_, i) => results[i].code !== 0);
      const done = rows.length - failed.length;
      this.dismiss();
      notify({
        title: `Restored ${done} Claude session${done === 1 ? "" : "s"}`,
        body: failed.length ? `Failed: ${failed.map((r) => r.name).join(", ")}` : rows.map((r) => r.name).join(", "),
        level: failed.length ? "warning" : "success",
        timeout: 4000,
      });
    });
  }

  key(e, cx) {
    const k = e.key;
    if (k === "escape" || k === "q") this.dismiss();
    else if (k === "enter" || k === "a") this.restore(this.rows ?? [], cx);
    else if (k === "t") {
      const row = this.currentRow();
      this.restore(row ? [row] : [], cx);
    } else return;
    cx.stop_propagation();
  }

  row(t, r, i) {
    const here = r.tab === this.current;
    const folder = !r.machine && r.cwd.startsWith(home()) ? `~${r.cwd.slice(home().length)}` : r.cwd;
    const where = r.machine ? `${r.machine} · ${r.space}` : r.space;
    return h_flex()
      .id(`cr-${i}`)
      .gap(10)
      .px(8)
      .py(4)
      .rounded(6)
      .when(here, (el) => el.bg(t.hover))
      .child(div().w(14).flex_none().text_color(t.accent).font_semibold().child(here ? "›" : ""))
      .child(div().flex_1().min_w_0().truncate().text_color(t.foreground).child(r.name))
      .child(div().w(44).flex_none().text_color(t.accent).child(r.alias))
      .child(div().w(190).flex_none().truncate().text_color(t.dim).child(`${where} · ${folder}`));
  }

  status(t) {
    if (this.busy) return div().text_color(t.muted).child("Restoring…");
    if (this.rows === null) return div().text_color(t.muted).child(`Finding sessions for ${this.candidates.length} tab(s)…`);
    const errors = this.errors.map((e) => div().text_color(t.blocked).child(e));
    if (this.rows.length === 0) {
      return v_flex().gap(4).child(div().text_color(t.muted).child("No tab without Claude matches a Claude session name.")).children(errors);
    }
    return v_flex().gap(4)
      .child(v_flex().id("cr-rows").max_h(420).overflow_y_scroll().gap(2).children(this.rows.map((r, i) => this.row(t, r, i))))
      .children(errors);
  }

  render() {
    const t = theme();
    const ready = !this.busy && this.rows?.length > 0;
    const hint = (key, label, on = true) => h_flex().gap(6)
      .child(div().text_color(on ? t.accent : t.dim).font_semibold().child(key))
      .child(div().text_color(t.dim).child(label));
    return v_flex()
      .id("terminal-max-claude-restore")
      .track_focus(this.handle)
      .on_key_down((e, cx) => this.key(e, cx))
      .size_full()
      .p(14)
      .gap(10)
      .rounded(8)
      .bg(t.popover)
      .text_size(13)
      .child(div().text_size(15).font_semibold().text_color(t.foreground).child("Restore Claude sessions"))
      .child(div().text_size(11.5).text_color(t.dim).child("Tabs without Claude whose name is a Claude session name"))
      .child(this.status(t))
      .child(h_flex().gap(16).text_size(12)
        .child(hint("enter / a", "restore all", ready))
        .child(hint("t", "current tab only", ready && this.currentRow() !== null))
        .child(hint("esc", "cancel")));
  }
}
