-- ctrl+a r: resume Claude in Rex windows (tabs) named like a Claude session whose Claude
-- is gone. Pure parts here; the action is in init.lua. Same rules as
-- claude/herdr-app/terminal-max-claude-restore/restore.js: a name a live Claude window
-- still uses is skipped; of windows sharing a name, the current one wins, else the
-- first; the window needs a shell to type into.

local M = {}

M.ACCOUNTS = { claude = true, clj = true, cls = true, cld = true }
M.SHELLS = { zsh = true, bash = true, sh = true, fish = true, dash = true, ksh = true, nu = true }

local function program(argv0)
  return ((argv0 or ""):match("([^/]*)$") or ""):gsub("^%-+", "")
end

-- Labels Rex gives a window itself, which never name a session.
function M.is_default_label(label)
  return label == nil or label:match("^%s*$") ~= nil or label:match("^Window %x+$") ~= nil
end

-- `windows`: {session_id, window_id, label, blocks = {{block_id, argv0}}}, in order.
-- Returns {name, session_id, window_id, block_id} per name to restore.
function M.candidates(windows, current_window)
  local live = {}
  for _, window in ipairs(windows) do
    for _, block in ipairs(window.blocks or {}) do
      if program(block.argv0) == "claude" then
        live[window.label] = true
      end
    end
  end
  local ordered = {}
  for _, window in ipairs(windows) do
    if window.window_id == current_window then
      table.insert(ordered, 1, window)
    else
      ordered[#ordered + 1] = window
    end
  end
  local seen, found = {}, {}
  for _, window in ipairs(ordered) do
    local name = window.label
    if not M.is_default_label(name) and not live[name] and not seen[name] then
      for _, block in ipairs(window.blocks or {}) do
        if M.SHELLS[program(block.argv0)] then
          seen[name] = true
          found[#found + 1] = { name = name, session_id = window.session_id, window_id = window.window_id, block_id = block.block_id }
          break
        end
      end
    end
  end
  -- Back in window order, the way they are listed in Rex.
  local position = {}
  for i, window in ipairs(windows) do
    position[window.window_id] = i
  end
  table.sort(found, function(a, b)
    return position[a.window_id] < position[b.window_id]
  end)
  return found
end

-- Candidates whose name sessions.py matched to a session of a known account.
function M.restorable(candidates, found)
  local rows = {}
  for _, c in ipairs(candidates) do
    local match = found[c.name]
    if match and M.ACCOUNTS[match.alias] and match.session and match.cwd then
      rows[#rows + 1] = {
        name = c.name, session_id = c.session_id, window_id = c.window_id, block_id = c.block_id,
        alias = match.alias, session = match.session, cwd = match.cwd,
      }
    end
  end
  return rows
end

function M.quote(text)
  return "'" .. tostring(text):gsub("'", "'\\''") .. "'"
end

function M.resume_command(row)
  return "cd " .. M.quote(row.cwd) .. " && " .. row.alias .. " --resume " .. M.quote(row.session)
end

-- sessions.py from the checkout (`dir` is this module's folder through the link).
function M.sessions_argv(dir, names)
  local argv = { "python3", dir .. "../../claude/herdr-app/terminal-max-claude-restore/sessions.py" }
  for _, name in ipairs(names) do
    argv[#argv + 1] = name
  end
  return argv
end

-- rex.ui.pick items, every one ticked, the current window's first.
function M.items(rows, current_window)
  local items = {}
  for _, row in ipairs(rows) do
    local item = {
      id = row.window_id, title = row.name, subtitle = row.cwd,
      detail = row.alias .. (row.window_id == current_window and " · this tab" or ""), selected = true,
    }
    if row.window_id == current_window then
      table.insert(items, 1, item)
    else
      items[#items + 1] = item
    end
  end
  return items
end

return M
