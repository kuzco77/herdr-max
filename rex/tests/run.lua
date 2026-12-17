-- Unit tests for the pure functions of rex/terminal_max, in Rex's own Lua:
--   rex do rex/tests/run.lua
-- Exits 1 when a test fails.

local here = debug.getinfo(1, "S").source:match("^@?(.*/)")
package.path = here .. "?.lua;" .. here .. "../?.lua;" .. here .. "../?/init.lua;" .. package.path

local t = require("lib")
for _, name in ipairs({ "links_test", "ids_test", "claude_test", "prefix_test", "worktree_test", "api_test", "accept_test", "restore_test" }) do
  t.file(name)
  local ok, err = pcall(require, name)
  if not ok then
    t.failed = t.failed + 1
    print("FAIL " .. name .. " did not load:\n  " .. tostring(err))
  end
end
local failed = t.report()
if failed > 0 then
  rex.stop(1)
end
