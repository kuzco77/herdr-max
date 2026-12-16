local t = require("lib")
local restore = require("terminal_max.restore")

local function win(session, id, label, ...)
  return { session_id = session, window_id = id, label = label, blocks = { ... } }
end
local function block(id, argv0)
  return { block_id = id, argv0 = argv0 }
end

local WINDOWS = {
  win("s1", "w1", "fix login", block("b1", "-zsh")),
  win("s1", "w2", "Window 1a2b3c4d", block("b2", "zsh")),
  win("s1", "w3", "live", block("b3", "claude")),
  win("s2", "w4", "live", block("b4", "zsh")),
  win("s2", "w5", "busy", block("b5", "nvim")),
  win("s2", "w6", "fix login", block("b6", "bash"), block("b7", "zsh")),
  win("s2", "w7", "editor", block("b8", "nvim"), block("b9", "fish")),
}

local function names(list)
  local out = {}
  for i, c in ipairs(list) do
    out[i] = c.name .. "@" .. c.window_id .. ":" .. c.block_id
  end
  return out
end

t.test("named windows with a shell and no Claude, one per name", function()
  t.eq(names(restore.candidates(WINDOWS)), { "fix login@w1:b1", "editor@w7:b9" })
end)

t.test("the current window wins a shared name", function()
  t.eq(names(restore.candidates(WINDOWS, "w6")), { "fix login@w6:b6", "editor@w7:b9" })
end)

t.test("window labels Rex makes itself are not names", function()
  t.ok(restore.is_default_label("Window 1a2b3c4d"))
  t.ok(restore.is_default_label(""))
  t.ok(restore.is_default_label(nil))
  t.ok(not restore.is_default_label("fix login"))
end)

t.test("restorable keeps names with a session of a known account", function()
  local cands = restore.candidates(WINDOWS)
  local found = {
    ["fix login"] = { alias = "cls", session = "uuid-1", cwd = "/r/app" },
    editor = { alias = "rm -rf", session = "uuid-2", cwd = "/r" },
  }
  local rows = restore.restorable(cands, found)
  t.eq(#rows, 1)
  t.eq({ rows[1].name, rows[1].alias, rows[1].session, rows[1].cwd, rows[1].block_id }, { "fix login", "cls", "uuid-1", "/r/app", "b1" })
end)

t.test("resume_command quotes folder and session", function()
  t.eq(restore.resume_command({ cwd = "/r/it's here", alias = "clj", session = "a b" }),
    "cd '/r/it'\\''s here' && clj --resume 'a b'")
end)

t.test("sessions_argv runs sessions.py from the checkout with the names", function()
  t.eq(restore.sessions_argv("/d/", { "fix login", "x" }),
    { "python3", "/d/../../claude/herdr-app/terminal-max-claude-restore/sessions.py", "fix login", "x" })
  local f = io.open(restore.sessions_argv(t.repo .. "rex/terminal_max/", {})[2])
  t.ok(f ~= nil, "sessions.py found")
  if f then f:close() end
end)

t.test("pick items start ticked, current window first", function()
  local rows = {
    { name = "a", window_id = "w1", alias = "claude", cwd = "/x" },
    { name = "b", window_id = "w2", alias = "cls", cwd = "/y" },
  }
  t.eq(restore.items(rows, "w2"), {
    { id = "w2", title = "b", subtitle = "/y", detail = "cls · this tab", selected = true },
    { id = "w1", title = "a", subtitle = "/x", detail = "claude", selected = true },
  })
end)
