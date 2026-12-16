local t = require("lib")
local accept = require("terminal_max.accept")

t.test("argv runs terminal_max.py from the checkout on this block", function()
  t.eq(accept.argv("/home/me/.config/rex/terminal_max/", "permissions", "block:1"), {
    "python3", "/home/me/.config/rex/terminal_max/../../scripts/terminal_max.py", "permissions", "rex:block:1",
  })
end)

t.test("off-all takes no block", function()
  t.eq(accept.argv("/d/", "off-all"), { "python3", "/d/../../scripts/terminal_max.py", "off-all" })
end)

t.test("env puts ~/.local/bin and Homebrew on PATH for hc", function()
  local env = accept.env("/home/me")
  t.ok(env.PATH:find("^/home/me/%.local/bin:"), env.PATH)
  t.ok(env.PATH:find("/opt/homebrew/bin", 1, true))
  t.ok(env.PATH:find("/usr/bin", 1, true))
end)

t.test("the script path reaches the checkout through the link", function()
  local dir = t.repo .. "rex/terminal_max/"
  local f = io.open(accept.argv(dir, "off-all")[2])
  t.ok(f ~= nil, "terminal_max.py found")
  if f then f:close() end
end)

t.test("message keeps the CLI's last line", function()
  t.eq(accept.message({ stdout = "a\nauto-accept 🔐 permissions only: rex:b\n", stderr = "" }), "auto-accept 🔐 permissions only: rex:b")
  t.eq(accept.message({ stdout = "", stderr = "terminal-max: boom\n" }), "terminal-max: boom")
end)

t.test("a failed run reports its error, not its last success line", function()
  t.eq(accept.message({ ok = false, stdout = "auto-accept off: rex:b\n", stderr = "still armed: t7 (busy)\n" }), "still armed: t7 (busy)")
  t.eq(accept.message({ ok = false, stdout = "only out\n", stderr = "" }), "only out")
end)

t.test("a pane on another host is armed by that host's own action", function()
  local ctx = { server = "Macbook", session_id = "session:s", block_id = "block:b", origin = "key" }
  t.eq(accept.forward("terminal_max_accept_permissions", ctx), {
    action = "terminal_max_accept_permissions", session_id = "session:s", block_id = "block:b", origin = "key",
  })
end)

t.test("off-all is forwarded without a block", function()
  local ctx = { server = "Macbook", session_id = "session:s", block_id = "block:b" }
  t.eq(accept.forward("terminal_max_accept_off_all", ctx), { action = "terminal_max_accept_off_all", session_id = "session:s" })
end)
