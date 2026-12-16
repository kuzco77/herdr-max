// The "Ask each time" popup for a clicked file link: 1 or n opens it in Neovim,
// 2 or s with the machine's default app, Esc closes. Opened by link.js.

import { View, div } from "gpui-kit";
import { v_flex, h_flex } from "gpui-base";
import { closeOverlay, exec, notify, props, theme, window } from "herdr";
import { openInNvim } from "./nvim.js";
import { systemOpenCommand } from "./open.js";

export default class AskOpen extends View {
  init(_props, cx) {
    this.handle = cx.focus_handle();
    this.handle.focus();
  }

  choose(choice, cx) {
    if (this.busy) return;
    this.busy = true;
    const { link, source, overlay } = props();
    // Closing the overlay cancels this copy's pending calls, so open first.
    cx.spawn(async () => {
      try {
        if (choice === "nvim") {
          await openInNvim({ link, source });
          return;
        }
        const [command, args] = systemOpenCommand(window()?.platform, link.path);
        const opened = await exec(command, args);
        if (opened.code !== 0) {
          notify({ title: "terminal-max-nvim", body: opened.stderr.trim() || `${command} could not open the file`, level: "warning" });
        }
      } finally {
        closeOverlay(overlay);
      }
    });
  }

  onKey(e, cx) {
    const k = e.key;
    if (k === "escape" || k === "q") closeOverlay(props().overlay);
    else if (k === "1" || k === "n" || k === "enter") this.choose("nvim", cx);
    else if (k === "2" || k === "s") this.choose("system", cx);
    else return;
    cx.stop_propagation();
  }

  row(t, id, key, label, choice) {
    return h_flex()
      .id(id)
      .gap(10)
      .px(8)
      .py(5)
      .rounded(6)
      .cursor_pointer()
      .hover((s) => s.bg(t.hover))
      .on_click((_e, cx) => this.choose(choice, cx))
      .child(div().w(14).flex_none().text_color(t.accent).font_semibold().child(key))
      .child(div().flex_1().text_color(t.foreground).child(label));
  }

  render(_cx) {
    const t = theme();
    const { link } = props() ?? {};
    const name = link?.path?.split(/[\\/]/).pop() ?? "";
    const where = link?.line ? `:${link.line}${link.column ? `:${link.column}` : ""}` : "";
    return v_flex()
      .id("terminal-max-nvim-ask")
      .track_focus(this.handle)
      .on_key_down((e, cx) => this.onKey(e, cx))
      .size_full()
      .p(10)
      .gap(4)
      .rounded(8)
      .bg(t.popover)
      .text_size(13)
      .child(div().px(8).pb(2).truncate().text_color(t.muted).child(`Open ${name}${where}`))
      .child(this.row(t, "ask-nvim", "1", "Neovim", "nvim"))
      .child(this.row(t, "ask-system", "2", "System default", "system"));
  }
}
