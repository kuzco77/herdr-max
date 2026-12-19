local t = require("lib")
local claude = require("terminal_max.claude")

t.test("accounts", function()
  t.eq(claude.ACCOUNTS, { "claude", "clj", "cls", "cld" })
end)

t.test("launch_argv passes the name as an argument, never as shell", function()
  local argv = claude.launch_argv("cls", "a; rm -rf ~")
  t.eq({ argv[1], argv[2] }, { "zsh", "-ic" })
  t.eq(argv[3], 'python3 -c "$2" "$1" 2>/dev/null; cls -n "$1"; exec zsh -i')
  t.eq(argv[4], "terminal-max-claude")
  t.eq(argv[5], "a; rm -rf ~")
  t.eq(argv[6], claude.PREFILL)
end)

t.test("launch_argv without a name", function()
  t.eq(claude.launch_argv("claude", ""), { "zsh", "-ic", "claude; exec zsh -i" })
end)

t.test("PREFILL and launch_argv match the Herdr mod", function()
  local js = t.read("claude/herdr-app/terminal-max-claude/command.js")
  t.eq(claude.PREFILL, js:match("PREFILL = `(.-)`;"))
  t.ok(js:find('"terminal-max-claude", name, PREFILL', 1, true), "argv[4] name")
end)

t.test("tab_name defaults to claude", function()
  t.eq(claude.tab_name(""), "claude")
  t.eq(claude.tab_name("  fix login "), "fix login")
end)

t.test("show_action selects the window of a session on this Mac", function()
  local action, args = claude.show_action({ client_id = "c", session_id = "s" }, "w2", nil)
  t.eq(action, "session.select")
  t.eq(args, { session_id = "s", window_id = "w2" })
end)

t.test("show_action goes to the tab of a session on another host", function()
  local ctx = { client_id = "c", session_id = "s", server = "Mac Mini" }
  local windows = { { window_id = "w1" }, { window_id = "w2" }, { window_id = "w3" } }
  local action, args = claude.show_action(ctx, "w2", windows)
  t.eq(action, "client.tab.goto")
  t.eq(args, { index = 2 })
  t.eq(claude.show_action(ctx, "w9", windows), nil)
end)

t.test("show_action does nothing without a client or a window", function()
  t.eq(claude.show_action({ session_id = "s" }, "w1", nil), nil)
  t.eq(claude.show_action({ client_id = "c", session_id = "s" }, nil, nil), nil)
end)
