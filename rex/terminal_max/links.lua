-- ctrl+a o: open a file named in the focused terminal in the session's Neovim.
-- Pure functions here; the action is in init.lua. Ported from
-- nvim/herdr-app/terminal-max-nvim/open.js.

local M = {}

-- `sh -c FIND_SOCKET sh <pid>` prints the default server socket of the Neovim whose
-- TUI process is <pid> and exits 1 when there is none. Neovim listens on
-- $TMPDIR/nvim.$USER/<random>/nvim.<pid>.0, where <pid> is the TUI's `nvim --embed`
-- child (or the process itself when it runs without one).
M.FIND_SOCKET = [[

dir="${TMPDIR:-$(getconf DARWIN_USER_TEMP_DIR)}"
for p in "$1" $(pgrep -P "$1"); do
  for s in "${dir%/}/nvim.$USER/"*"/nvim.$p.0"; do
    [ -S "$s" ] && { echo "$s"; exit 0; }
  done
done
exit 1]]

-- Lines kept from the end of the scrollback: the screen and 200 lines above it, read
-- from at most the last TAIL_BYTES of it.
M.SCAN_LINES = 260
M.TAIL_BYTES = 262144

-- Characters of a path; anything else ends it.
local PATH_CHARS = "[%w%._%-/~+@]"

function M.tail(text, count)
  local lines = {}
  for line in (text .. "\n"):gmatch("(.-)\n") do
    lines[#lines + 1] = line
  end
  while #lines > 0 and lines[#lines] == "" do
    lines[#lines] = nil
  end
  local first = math.max(1, #lines - count + 1)
  return table.concat(lines, "\n", first, #lines)
end

function M.pwd_from_url(url)
  if not url or url == "" then
    return nil
  end
  local path = url:match("^file://[^/]*(/.*)$") or url
  return (path:gsub("%%(%x%x)", function(hex)
    return string.char(tonumber(hex, 16))
  end))
end

local function normalize(path)
  local parts = {}
  for part in path:gmatch("[^/]+") do
    if part == ".." then
      parts[#parts] = nil
    elseif part ~= "." then
      parts[#parts + 1] = part
    end
  end
  return "/" .. table.concat(parts, "/")
end

local function resolve(path, pwd, home)
  if path:sub(1, 1) == "/" then
    return normalize(path)
  end
  if path:sub(1, 2) == "~/" then
    return home and normalize(home .. path:sub(2)) or nil
  end
  return pwd and normalize(pwd .. "/" .. path) or nil
end

-- {path, line?, column?} parsed from one token such as `src/app.py:12:5:`.
local function parse(token)
  token = token:gsub("[,.:]+$", "")
  local path, line, column = token:match("^(.-):(%d+):(%d+)$")
  if not path then
    path, line = token:match("^(.-):(%d+)$")
  end
  path = path or token
  if path == "" or not path:find("[%./]") then
    return nil
  end
  return { path = path, line = tonumber(line), column = tonumber(column), text = token }
end

-- Files named in `text` that `exists(path)` confirms, newest first: the bottom line
-- first, right to left in a line. Relative paths resolve against `pwd`, `~/` against
-- `home`. Each path:line:column is listed once.
function M.find_links(text, pwd, exists, home)
  if pwd then
    pwd = pwd:gsub("/+$", "")
  end
  local lines = {}
  for line in (text .. "\n"):gmatch("(.-)\n") do
    lines[#lines + 1] = line
  end
  local found, seen = {}, {}
  for index = #lines, 1, -1 do
    -- Blank out URLs so their paths are not read as files.
    local line = lines[index]:gsub("%a[%w+.-]*://%S+", " ")
    local tokens = {}
    for token in line:gmatch(PATH_CHARS .. "+[:%d]*") do
      tokens[#tokens + 1] = token
    end
    for i = #tokens, 1, -1 do
      local link = parse(tokens[i])
      local path = link and resolve(link.path, pwd, home)
      if path and exists(path) then
        local key = path .. ":" .. tostring(link.line) .. ":" .. tostring(link.column)
        if not seen[key] then
          seen[key] = true
          found[#found + 1] = { path = path, line = link.line, column = link.column, text = link.text }
        end
      end
    end
  end
  return found
end

function M.is_nvim(process)
  local fg = process and process.foreground
  if not fg then
    return false
  end
  return fg.argv0 == "nvim" or fg.name == "nvim"
end

-- The program to send keys with: the running Neovim's own binary, so it works when the
-- Rex server's PATH has no Homebrew (an app started by launchd).
function M.nvim_program(process)
  local fg = process and process.foreground
  return (fg and fg.path and fg.path ~= "") and fg.path or "nvim"
end

-- The last `want` bytes of a terminal's screen and scrollback, from the first whole
-- line. `call(method, args)` calls a terminal method (format, blob_read) and returns
-- its reply or nil and an error. format sends only `first` bytes of a long output; the
-- tail is read with blob_read from near the end, never the whole scrollback.
function M.read_tail(call, want, first)
  local reply, err = call("format", { trim = true, unwrap = true, max_bytes = first })
  if reply == nil then
    return nil, err
  end
  local content = reply.content or ""
  if not reply.id then
    return content
  end
  local start = math.max(0, (reply.total or #content) - want)
  local parts, offset = {}, start
  if start < #content then
    parts[1], offset = content:sub(start + 1), #content
  end
  local skip = 0
  while true do
    local part, why = call("blob_read", { id = reply.id, offset = offset + skip, max_bytes = 983040 })
    if part == nil then
      -- An offset inside a UTF-8 character: move to the next byte, at most three times.
      if #parts > 0 or skip >= 3 then
        return nil, why
      end
      skip = skip + 1
    else
      local data = part.data or ""
      parts[#parts + 1] = data
      offset, skip = offset + skip + #data, 0
      if part.eof or data == "" then
        break
      end
    end
  end
  local text = table.concat(parts)
  if start > 0 then
    text = text:gsub("^[^\n]*\n", "", 1)
  end
  return text
end

-- Keys for `nvim --remote-send` that open the file from any mode and put the cursor on
-- line:column.
function M.open_keys(link)
  local literal = link.path:gsub("'", "''"):gsub("<", "<lt>")
  local jump = ""
  if link.line then
    jump = string.format(" | call cursor(%d,%d) | normal! zz", link.line, link.column or 1)
  end
  return "<C-\\><C-N>:execute 'edit' fnameescape('" .. literal .. "')" .. jump .. "<CR>"
end

-- argv that starts a new Neovim on the file at line:column.
function M.nvim_argv(link)
  if link.line then
    return { "nvim", string.format("+call cursor(%d,%d)", link.line, link.column or 1), link.path }
  end
  return { "nvim", link.path }
end

return M
