-- The ctrl+a keys: bindings.json (shared with scripts/rex_config.py, which checks them
-- against the keymap before ./setup installs) and the ? help list.

local M = {}

local DIR = debug.getinfo(1, "S").source:match("^@?(.*/)")
local PREFIX = "ctrl+a>"
local ARROWS = { left = "←", right = "→", up = "↑", down = "↓" }
local SHIFTED = { ["/"] = "?" }

function M.load()
  local file = assert(io.open(DIR .. "bindings.json"))
  local text = file:read("*a")
  file:close()
  return assert(rex.json.decode(text))
end

-- The key after ctrl+a, as the Herdr prefix menu shows it: T for shift+t, ? for shift+/.
function M.display_key(key)
  local rest = key:sub(1, #PREFIX) == PREFIX and key:sub(#PREFIX + 1) or key
  local shifted = rest:match("^shift%+(.)$")
  if shifted then
    return SHIFTED[shifted] or shifted:upper()
  end
  return ARROWS[rest] or rest
end

-- Custom actions defined in init.lua have no dot in their name.
function M.is_lua(binding)
  return not binding.action:find(".", 1, true)
end

function M.find(bindings, key)
  for _, binding in ipairs(bindings) do
    if binding.key == key then
      return binding
    end
  end
  return nil
end

-- The bindings whose key `existing` (rex.bindings(): what the config bound before it
-- required terminal_max) does not bind outside a mode. ./setup refused to install when
-- one of those was bound to something else, so the rest are the same binding: binding
-- them again would only make Rex warn about a duplicate.
function M.unbound(bindings, existing)
  local taken = {}
  for _, binding in ipairs(existing or {}) do
    if not binding.mode then
      taken[binding.key] = true
    end
  end
  local out = {}
  for _, binding in ipairs(bindings) do
    if not taken[binding.key] then
      out[#out + 1] = binding
    end
  end
  return out
end

-- rex.ui.pick items for ?: every binding but ? itself.
function M.help_items(bindings)
  local items = {}
  for _, binding in ipairs(bindings) do
    if binding.action ~= "terminal_max_help" then
      items[#items + 1] = { id = binding.key, title = binding.title, detail = M.display_key(binding.key) }
    end
  end
  return items
end

return M
