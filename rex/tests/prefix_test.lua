local t = require("lib")
local prefix = require("terminal_max.prefix")

local BINDINGS = {
  { key = "ctrl+a>t", title = "New tab", action = "client.tab.new" },
  { key = "ctrl+a>shift+t", title = "Rename tab", action = "client.tab.rename" },
  { key = "ctrl+a>shift+/", title = "All ctrl+a keys", action = "terminal_max_help" },
  { key = "ctrl+a>v", title = "Split right", action = "pane.split", args = { direction = "right" } },
}

t.test("shipped bindings load from bindings.json", function()
  local list = prefix.load()
  t.ok(#list > 30, "count")
  t.eq(list[2], { key = "ctrl+a>t", title = "New tab", action = "client.tab.new" })
end)

t.test("auto-accept keys are bound like the Herdr menu", function()
  local list = prefix.load()
  t.eq(prefix.find(list, "ctrl+a>y").action, "terminal_max_accept")
  t.eq(prefix.find(list, "ctrl+a>u").action, "terminal_max_accept_permissions")
  t.eq(prefix.find(list, "ctrl+a>shift+y").action, "terminal_max_accept_off_all")
end)

t.test("ctrl+a r restores Claude sessions", function()
  t.eq(prefix.find(prefix.load(), "ctrl+a>r").action, "terminal_max_restore")
end)

t.test("display_key reads like the Herdr prefix menu", function()
  t.eq(prefix.display_key("ctrl+a>t"), "t")
  t.eq(prefix.display_key("ctrl+a>shift+t"), "T")
  t.eq(prefix.display_key("ctrl+a>shift+/"), "?")
  t.eq(prefix.display_key("ctrl+a>left"), "←")
  t.eq(prefix.display_key("ctrl+a>ctrl+a"), "ctrl+a")
end)

t.test("help_items lists every binding but the help itself", function()
  t.eq(prefix.help_items(BINDINGS), {
    { id = "ctrl+a>t", title = "New tab", detail = "t" },
    { id = "ctrl+a>shift+t", title = "Rename tab", detail = "T" },
    { id = "ctrl+a>v", title = "Split right", detail = "v" },
  })
end)

t.test("find returns a binding by key", function()
  t.eq(prefix.find(BINDINGS, "ctrl+a>v").args, { direction = "right" })
  t.eq(prefix.find(BINDINGS, "nope"), nil)
end)

t.test("is_lua tells custom actions from client actions", function()
  t.ok(prefix.is_lua(BINDINGS[3]))
  t.ok(not prefix.is_lua(BINDINGS[4]))
end)

t.test("unbound skips keys the config already bound outside a mode", function()
  local existing = {
    { key = "ctrl+a>t", action = "client.tab.new" },
    { key = "ctrl+a>v", mode = "resize", action = "pane.resize" },
  }
  local keys = {}
  for i, b in ipairs(prefix.unbound(BINDINGS, existing)) do
    keys[i] = b.key
  end
  t.eq(keys, { "ctrl+a>shift+t", "ctrl+a>shift+/", "ctrl+a>v" })
end)
