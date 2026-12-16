local t = require("lib")
local worktree = require("terminal_max.worktree")

t.test("slug keeps letters, digits, dot, dash and underscore", function()
  t.eq(worktree.slug("feat/rex port"), "feat-rex-port")
  t.eq(worktree.slug("--fix_1.2--"), "fix_1.2")
  t.eq(worktree.slug("a//b"), "a-b")
end)

t.test("slug of a name without letters or digits is nil", function()
  t.eq(worktree.slug("///"), nil)
  t.eq(worktree.slug("  "), nil)
end)

t.test("argv passes branch and slug as arguments", function()
  t.eq(worktree.argv("feat/x y"), { "sh", "-c", worktree.SCRIPT, "sh", "feat/x y", "feat-x-y" })
end)

t.test("parse_dir reads the marked line, ignoring other output", function()
  t.eq(worktree.parse_dir("Preparing worktree\nHEAD is now at 1a2b\nTERMINAL_MAX_WORKTREE=/h/.herdr/worktrees/r/x\n"), "/h/.herdr/worktrees/r/x")
  t.eq(worktree.parse_dir("fatal: not a git repository"), nil)
end)

t.test("the script names the folder like Herdr's worktree dialog", function()
  t.ok(worktree.SCRIPT:find('$HOME/.herdr/worktrees/$name/$2', 1, true), "folder")
  t.ok(worktree.SCRIPT:find("worktree add -b", 1, true), "new branch")
end)
