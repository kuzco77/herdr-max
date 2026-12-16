local t = require("lib")
local ids = require("terminal_max.ids")

local VIEW = {
  session_id = "session:s1",
  label = "work",
  windows = {
    { window_id = "window:w1", label = "nvim", layers = { { blocks = { { block_id = "block:b1", label = "shell" } } } } },
    {
      window_id = "window:w2",
      label = "claude",
      layers = {
        { blocks = { { block_id = "block:b2", label = "" } } },
        { blocks = { { block_id = "block:b3", label = "float" } } },
      },
    },
  },
}
local CTX = { session_id = "session:s1", block_id = "block:b3", client_id = "client:c1" }
local STATUS = { records = { { state = "working", app = "claude-code" } } }

t.test("rows for a block with status and pwd", function()
  t.eq(ids.id_rows(CTX, VIEW, STATUS, "/repo"), {
    { "session", "session:s1", "work" },
    { "window", "window:w2", "claude" },
    { "block", "block:b3", "float" },
    { "client", "client:c1", "" },
    { "agent", "claude-code", "" },
    { "state", "working", "" },
    { "pwd", "/repo", "" },
  })
end)

t.test("rows skip what has no value", function()
  local ctx = { session_id = "session:s1", block_id = "block:b2" }
  t.eq(ids.id_rows(ctx, VIEW, { records = {} }, nil), {
    { "session", "session:s1", "work" },
    { "window", "window:w2", "claude" },
    { "block", "block:b2", "" },
  })
end)

t.test("a block not in the view still lists its id", function()
  local ctx = { session_id = "session:s1", block_id = "block:gone" }
  t.eq(ids.id_rows(ctx, VIEW, nil, nil), { { "session", "session:s1", "work" }, { "block", "block:gone", "" } })
end)

t.test("the newest status record wins", function()
  local status = { records = { { state = "idle", app = "pi" }, { state = "blocked", app = "codex" } } }
  local rows = ids.id_rows({ block_id = "block:b1" }, VIEW, status, nil)
  t.eq(rows[#rows - 1], { "agent", "codex", "" })
  t.eq(rows[#rows], { "state", "blocked", "" })
end)

t.test("all_line joins label=value", function()
  t.eq(ids.all_line({ { "session", "session:s1", "work" }, { "pwd", "/repo", "" } }), "session=session:s1 pwd=/repo")
end)

t.test("clean_id drops a copied label and spaces", function()
  t.eq(ids.clean_id("  block=block:b3 "), "block:b3")
  t.eq(ids.clean_id("window:w2"), "window:w2")
  t.eq(ids.clean_id("   "), nil)
end)
