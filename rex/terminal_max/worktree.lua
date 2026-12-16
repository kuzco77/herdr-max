-- ctrl+a G: a new git worktree for a typed branch, in the folder Herdr's worktree
-- dialog uses (~/.herdr/worktrees/<repo>/<branch slug>), opened in a new window.
-- Pure parts here; the action is in init.lua.

local M = {}

-- sh -c SCRIPT sh <branch> <slug>, run in the focused terminal's folder on this
-- machine (Rex 1.0.1 has no rex.exec.session). Adds the worktree (a new branch from HEAD unless it exists) and
-- prints TERMINAL_MAX_WORKTREE=<folder>.
M.SCRIPT = [[
set -e
common=$(git rev-parse --path-format=absolute --git-common-dir)
main=${common%/.git}
name=$(basename "$main")
[ "$name" = .bare ] && name=$(basename "$(dirname "$main")")
dir="$HOME/.herdr/worktrees/$name/$2"
if git show-ref --verify --quiet "refs/heads/$1"; then
  git worktree add "$dir" "$1"
else
  git worktree add -b "$1" "$dir" HEAD
fi
echo "TERMINAL_MAX_WORKTREE=$dir"]]

-- The folder name for a branch: runs of anything but ASCII letters, digits, `.`, `_`
-- and `-` become `-`. nil when nothing is left.
function M.slug(branch)
  local name = (branch or ""):gsub("[^%w%._%-]+", "-"):gsub("^%-+", ""):gsub("%-+$", "")
  return name ~= "" and name or nil
end

function M.argv(branch)
  return { "sh", "-c", M.SCRIPT, "sh", branch, M.slug(branch) }
end

function M.parse_dir(output)
  return (output or ""):match("TERMINAL_MAX_WORKTREE=([^\r\n]+)")
end

return M
