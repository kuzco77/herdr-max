import { View, div } from "gpui-kit";
import { v_flex, h_flex } from "gpui-base";
import { closeOverlay, focused, hc, nextCommand, openOverlay, panes, props, run, spaces, theme } from "herdr";

// Opened by ctrl-a (keys.json, bound by scripts/install-herdr-app.sh); ctrl-a again
// while open arrives as terminal-max-prefix.send-prefix and sends a literal ctrl-a.
// Mirrors the herdr TUI keymap (~/.config/herdr/config.toml: prefix ctrl+a, its
// overrides and [[keys.command]] entries, plus TUI defaults the app has a command for).
// Each binding is [key, label, command, args, repeatable]; command may be a function.
// Only repeatable actions start a timer: the first key after Ctrl+A can take as long as you like.
const REPEAT_MS = 500;

function newWorktree() {
  openOverlay({
    mod: "worktree", kind: "dialog", width: 460, height: 280,
    props: { space: spaces().find((s) => s.active)?.id, folder: panes().find((p) => p.focused)?.cwd, action: "new" },
  });
}

const BINDINGS = [
  ["t", "New tab", "tab.new"],
  ["c", "New claude tab (pick account + name)", "mod.open", { name: "terminal-max-claude" }],
  ["r", "Restore Claude sessions (all / current tab)", "mod.open", { name: "terminal-max-claude-restore" }],
  ["T", "Rename tab", "tab.rename"],
  ["X", "Close tab", "tab.close"],
  ["v", "Split right", "pane.split", { direction: "right" }],
  ["h", "Split down", "pane.split", { direction: "down" }],
  ["x", "Close pane", "pane.close"],
  ["z", "Zoom pane", "pane.zoom"],
  ["left", "Focus left", "pane.go", { direction: "left" }, true],
  ["down", "Focus down", "pane.go", { direction: "down" }, true],
  ["up", "Focus up", "pane.go", { direction: "up" }, true],
  ["right", "Focus right", "pane.go", { direction: "right" }, true],
  ["H", "Swap pane left", "pane.swap", { direction: "left" }, true],
  ["J", "Swap pane down", "pane.swap", { direction: "down" }, true],
  ["K", "Swap pane up", "pane.swap", { direction: "up" }, true],
  ["L", "Swap pane right", "pane.swap", { direction: "right" }, true],
  ["N", "New space", "space.new"],
  ["W", "Rename space", "space.rename"],
  ["D", "Close space", "space.close"],
  ["G", "New worktree", newWorktree],
  ["w", "Space picker", "mod.open", { name: "picker" }],
  ["g", "Go to (picker)", "mod.open", { name: "picker" }],
  ["s", "Settings", "app.settings"],
  ["b", "Toggle sidebar", "layout.toggle", { id: "sidebar" }],
  ["i", "Pane/tab/agent ids", "mod.open", { name: "terminal-max-ids" }],
  ["y", "Auto-accept: toggle pane", "terminal-max-accept.toggle"],
  ["u", "Auto-accept: permissions only", "terminal-max-accept.toggle-permissions"],
  ["Y", "Auto-accept: off everywhere", "terminal-max-accept.disarm-all"],
  ...Array.from({ length: 9 }, (_, i) => [String(i + 1), `Tab ${i + 1}`, "tab.select", { index: i + 1 }]),
];

function forwardKey(e, key) {
  if (["enter", "tab", "backspace", "left", "right", "up", "down", "space"].includes(e.key)) return e.key;
  if (key === " ") return "space";
  if (/^[A-Z]$/.test(key)) return `shift+${key.toLowerCase()}`;
  if (key.length === 1 && "abcdefghijklmnopqrstuvwxyz0123456789`\\[],=-.';/".includes(key)) return key === "\\" ? "backslash" : key;
  return null;
}

export default class Prefix extends View {
  init(_props, cx) {
    this.handle = cx.focus_handle();
    this.handle.focus();
    this.repeat = false;
    this.generation = 0;
    this.all = false;
    // The mod-specific key binding beats the global opener while we're open.
    cx.spawn(async (cx) => {
      for (;;) {
        await nextCommand();
        this.sendPrefix(cx);
      }
    });
  }

  dismiss() {
    closeOverlay(props().overlay);
  }

  send(key, cx) {
    this.generation++;
    const terminal = focused()?.terminal;
    if (!terminal) return this.dismiss();
    // hc starts its subprocess at the call, before closing cancels this view's tasks.
    const pending = hc(["keys", terminal, key]);
    cx.spawn(async () => {
      const result = await pending;
      if (result.code !== 0) console.log(`terminal-max-prefix: ${result.stderr}`);
    });
    this.dismiss();
  }

  sendPrefix(cx) {
    this.send("ctrl+a", cx);
  }

  key(e, cx) {
    cx.stop_propagation();
    const m = e.modifiers;
    if (e.key === "escape") return this.dismiss();
    if (m.control && e.key === "a") return this.sendPrefix(cx);
    const plain = !m.control && !m.alt && !m.platform;
    const key = plain ? (e.key_char ?? (m.shift && e.key.length === 1 ? e.key.toUpperCase() : e.key)) : e.key;
    if (plain && key === "?") {
      this.all = !this.all;
      this.repeat = false;
      this.generation++;
      cx.notify();
      return;
    }
    const binding = plain && BINDINGS.find((b) => b[0] === key);
    if (!binding) {
      const forwarded = this.repeat && plain && forwardKey(e, key);
      if (forwarded) return this.send(forwarded, cx);
      return this.dismiss();
    }
    const [, , command, args = {}, repeatable = false] = binding;
    if (!repeatable) this.dismiss();
    if (typeof command === "function") command();
    else run(command, args);
    if (repeatable) {
      this.repeat = true;
      const generation = ++this.generation;
      cx.timer.after(REPEAT_MS, () => {
        if (this.generation === generation) this.dismiss();
      });
      cx.notify();
    }
  }

  render() {
    const t = theme();
    const rows = this.all ? BINDINGS : BINDINGS.filter(([key]) => !["left", "right", "up", "down"].includes(key) && !/^\d$/.test(key));
    return v_flex().id("terminal-max-prefix").track_focus(this.handle)
      .on_key_down((e, cx) => this.key(e, cx))
      .p(14).gap(8).bg(t.popover).text_color(t.foreground).text_size(12)
      .child(h_flex().justify_between().child(div().font_semibold().child(this.repeat ? `Repeat · ${REPEAT_MS} ms` : "Ctrl+A · waiting for a key"))
        .child(div().text_color(t.muted).child("Esc cancel · ^A send prefix")))
      .child(v_flex().h(280).min_h(0).overflow_y_scrollbar().children(rows.map(([key, label, , , repeatable]) =>
        h_flex().h(20).flex_none().items_center().gap(12).child(div().w(40).text_color(t.accent).child(key))
          .child(div().flex_1().child(label)).child(div().text_color(t.dim).child(repeatable ? "repeat" : "")))))
      .child(div().text_color(t.muted).child("1–9 tabs · arrows focus · ? all bindings"));
  }
}
