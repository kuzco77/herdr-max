// One popup: type the tab + Claude session name, pick plain claude or an account (clj / cls / cld),
// press Enter. Opens a new tab with that name running `<alias> -n <name>`, so the
// Claude session name matches the tab. Opened from tmux-prefix (ctrl-a c).
// Claude opens with the name typed in its prompt, not sent, ready for more detail.
//
// Keys: type = name, up/down or tab/shift-tab = account, Enter = open, Esc = cancel.
// The aliases are zsh functions (~/.zshrc.local), so the tab runs them via `zsh -ic`.

import { View, div } from "gpui-kit";
import { v_flex, h_flex, InputState, Input } from "gpui-base";
import { closeOverlay, props, run, theme } from "herdr";
import { launchArgv } from "./command.js";

const ACCOUNTS = [
  { alias: "claude", owner: "default" },
  { alias: "clj", owner: "jake" },
  { alias: "cls", owner: "james" },
  { alias: "cld", owner: "daniel" },
];

const DEFAULT_NAME = "claude";

export default class ClaudeLauncher extends View {
  init(_props, cx) {
    this.selected = 0;
    this.handle = cx.focus_handle();
    this.input = InputState.new({ value: "" });
    this.input.on("submit", () => this.launch());
    this.input.focus();
    cx.timer.after(100, () => this.input.focus());
  }

  dismiss() {
    closeOverlay(props().overlay);
  }

  select(index, cx) {
    this.selected = (index + ACCOUNTS.length) % ACCOUNTS.length;
    this.input.focus();
    cx.notify();
  }

  launch() {
    const name = this.input.value().trim();
    this.dismiss();
    run("tab.new", { name: name || DEFAULT_NAME, argv: launchArgv(ACCOUNTS[this.selected].alias, name) });
  }

  key(e, cx) {
    const shift = e.modifiers.shift;
    if (e.key === "escape") this.dismiss();
    else if (e.key === "down" || (e.key === "tab" && !shift)) this.select(this.selected + 1, cx);
    else if (e.key === "up" || (e.key === "tab" && shift)) this.select(this.selected - 1, cx);
    else return;
    cx.stop_propagation();
  }

  accountRow(t, account, index) {
    const active = index === this.selected;
    return h_flex()
      .id(`cl-${account.alias}`)
      .gap(12)
      .px(8)
      .py(5)
      .rounded(6)
      .cursor_pointer()
      .when(active, (el) => el.bg(t.hover))
      .hover((s) => s.bg(t.hover))
      .on_click((_e, cx) => this.select(index, cx))
      .child(div().w(14).flex_none().text_color(t.accent).font_semibold().child(active ? "›" : ""))
      .child(div().w(52).flex_none().text_color(active ? t.foreground : t.muted).font_semibold().child(account.alias))
      .child(div().flex_1().text_color(t.dim).child(account.owner));
  }

  render() {
    const t = theme();
    const hint = (key, label) => h_flex().gap(6)
      .child(div().text_color(t.accent).font_semibold().child(key))
      .child(div().text_color(t.dim).child(label));
    return v_flex()
      .id("terminal-max-claude")
      .track_focus(this.handle)
      .on_key_down((e, cx) => this.key(e, cx))
      .size_full()
      .p(14)
      .gap(10)
      .rounded(8)
      .bg(t.popover)
      .text_size(13)
      .child(div().text_size(15).font_semibold().text_color(t.foreground).child("New Claude tab"))
      .child(div().text_size(11.5).text_color(t.dim).child(`Tab + session name (empty = "${DEFAULT_NAME}")`))
      .child(Input.new(this.input).h(36).px(10).rounded(9).border_1().border_color(t.accent).bg(t.background).text_size(12.8).text_color(t.foreground))
      .child(v_flex().gap(2).children(ACCOUNTS.map((a, i) => this.accountRow(t, a, i))))
      .child(h_flex().gap(16).text_size(12)
        .child(hint("↑↓ / tab", "account"))
        .child(hint("enter", "open"))
        .child(hint("esc", "cancel")));
  }
}
