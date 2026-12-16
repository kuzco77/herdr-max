-- ctrl+a i: the ids of the focused block, to copy or to go to. Pure functions here;
-- the action is in init.lua. Ported from ids/herdr-app/terminal-max-ids/rows.js.

local M = {}

local function find_block(view, block_id)
  for _, window in ipairs((view and view.windows) or {}) do
    for _, layer in ipairs(window.layers or {}) do
      for _, block in ipairs(layer.blocks or {}) do
        if block.block_id == block_id then
          return window, block
        end
      end
    end
  end
  return nil, nil
end

-- The status record a program reported last (by updated_at, else the last one).
local function latest(status)
  local best
  for _, record in ipairs((status and status.records) or {}) do
    if not best or (record.updated_at or "") >= (best.updated_at or "") then
      best = record
    end
  end
  return best
end

-- {label, value, note} for each id of ctx.block_id that has a value.
-- `view` is session.view, `status` the block's program_status, `pwd` its directory.
function M.id_rows(ctx, view, status, pwd)
  local window, block = find_block(view, ctx.block_id)
  local record = latest(status) or {}
  local rows = {
    { "session", ctx.session_id or (view and view.session_id), view and view.label },
    { "window", window and window.window_id, window and window.label },
    { "block", ctx.block_id, block and block.label },
    { "client", ctx.client_id },
    { "agent", record.effective_app or record.app },
    { "state", record.state },
    { "pwd", pwd },
  }
  local out = {}
  for _, row in ipairs(rows) do
    if row[2] and row[2] ~= "" then
      out[#out + 1] = { row[1], row[2], row[3] or "" }
    end
  end
  return out
end

-- Every row as label=value, space separated: the "All" copy.
function M.all_line(rows)
  local parts = {}
  for i, row in ipairs(rows) do
    parts[i] = row[1] .. "=" .. row[2]
  end
  return table.concat(parts, " ")
end

-- A typed or pasted id without spaces or a copied `label=` in front; nil when empty.
function M.clean_id(text)
  local id = (text or ""):gsub("^%s+", ""):gsub("%s+$", ""):gsub("^%a+=", "")
  return id ~= "" and id or nil
end

return M
