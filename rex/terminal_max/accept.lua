-- ctrl+a y / u / shift+y: auto-accept on this Rex pane, through scripts/terminal_max.py
-- (the same toggle rules and messages as `terminal-max y|u|Y`). The supervisor answers.

local M = {}

-- `dir` is this module's folder as Rex loaded it (~/.config/rex/terminal_max/, a link
-- into the checkout); the kernel resolves `link/..` inside the checkout, so ../../ is
-- the checkout's root.
function M.argv(dir, command, block)
  local argv = { "python3", dir .. "../../scripts/terminal_max.py", command }
  if block then
    argv[#argv + 1] = "rex:" .. block
  end
  return argv
end

-- The Rex server's PATH lacks ~/.local/bin (hc, for Herdr terminals in off-all) and
-- Homebrew.
function M.env(home)
  return { PATH = home .. "/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin" }
end

-- The line to report: the CLI's last line of output, else of its errors. A failed run
-- reports its errors first (off-all prints what it did turn off before failing).
function M.message(result)
  local out, err = result.stdout or "", result.stderr or ""
  local text = out ~= "" and out or err
  if result.ok == false and err ~= "" then
    text = err
  end
  local last = ""
  for line in text:gmatch("[^\n]+") do
    last = line
  end
  return last
end

return M
