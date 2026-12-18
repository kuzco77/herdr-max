-- terminal-max for Rex: the ctrl+a keys of the Herdr prefix menu, and Terminal Max
-- actions in the command palette (Claude launcher, ids, open a file in Neovim, new
-- worktree, key help). Loaded by the block ./setup adds to ~/.config/rex/init.lua.

local accept = require("terminal_max.accept")
local claude = require("terminal_max.claude")
local ids = require("terminal_max.ids")
local links = require("terminal_max.links")
local prefix = require("terminal_max.prefix")
local restore = require("terminal_max.restore")
local worktree = require("terminal_max.worktree")

local TERMINAL = "com.superlogical.terminal"
local SHELL = "com.superlogical.terminal.shell"
local CATEGORY = "Terminal Max"
-- This module's folder as Rex loaded it (a link into the checkout); ../../ is the checkout.
local DIR = debug.getinfo(1, "S").source:match("^@?(.*/)")

local function must(result, err)
  if result == nil then
    error(err, 0)
  end
  return result
end

local function trim(text)
  return ((text or ""):gsub("^%s+", ""):gsub("%s+$", ""))
end

-- The folder the block's shell last reported, else its foreground program's.
local function block_pwd(block_id)
  local reported = rex.block.call(TERMINAL, "pwd", { block_id = block_id })
  local pwd = reported and links.pwd_from_url(reported.pwd)
  if pwd then
    return pwd
  end
  local process = rex.block.call(TERMINAL, "process", { block_id = block_id })
  return process and process.foreground and process.foreground.cwd
end

local function each_block(view, fn)
  for _, window in ipairs((view and view.windows) or {}) do
    for _, layer in ipairs(window.layers or {}) do
      for _, block in ipairs(layer.blocks or {}) do
        if fn(window, block) then
          return
        end
      end
    end
  end
end

local function copy(text)
  local r, err = rex.exec({ "pbcopy" }, { stdin = text, timeout = 5 })
  if r == nil or not r.ok then
    error("could not copy: " .. (err or (r and r.stderr) or "pbcopy failed"), 0)
  end
end

local function new_window(label, options)
  return must(rex.session.new_window({
    window_label = label,
    layout = rex.layout.block({ flavor = SHELL, options = options }),
  }))
end

-- The app keeps showing the tab the key was pressed in, even though the new window is
-- the session's active one; a client action switches it (claude.show_action). Only for
-- a key or palette run (ctx.client_id); a failure leaves the window open, just not shown.
local function show_window(ctx, created)
  local window_id = created and created.window_id
  local windows
  if ctx.server and window_id then
    local view = rex.session.view({})
    windows = view and view.windows
  end
  local action, args = claude.show_action(ctx, window_id, windows)
  if action then
    pcall(rex.client.queue, action, args)
  end
end

-- The name, or name-2, name-3, … when a window in this session or a live Claude on this
-- machine has it (`terminal-max free-name`). Claude renames a session that takes a live
-- one's name, so the tab and ctrl+a r would no longer match it. Any failure keeps the name.
local function free_name(name)
  local argv = { "python3", DIR .. "../../scripts/terminal_max.py", "free-name", name }
  local view = rex.session.view({})
  for _, window in ipairs((view and view.windows) or {}) do
    argv[#argv + 1] = window.label or ""
  end
  local r = rex.exec(argv, { env = accept.env(os.getenv("HOME") or ""), timeout = 5 })
  local picked = r and r.ok and trim(r.stdout) or ""
  return picked ~= "" and picked or name
end

local actions = {}

-- ctrl+a c ----------------------------------------------------------------------

function actions.terminal_max_claude(ctx)
  local name = rex.ui.input({
    title = "New Claude tab: tab + session name",
    placeholder = "empty: a plain claude tab",
    confirm = "Next: account",
  })
  if name == nil then
    return
  end
  name = trim(name)
  local items = {}
  for _, alias in ipairs(claude.ACCOUNTS) do
    items[#items + 1] = { id = alias, title = alias, icon = "person" }
  end
  local account = rex.ui.pick({ title = "Claude account for " .. claude.tab_name(name), items = items })
  if account == nil then
    return
  end
  if name ~= "" then
    name = free_name(name)
  end
  show_window(ctx, new_window(claude.tab_name(name), { command = claude.launch_argv(account, name), cwd = block_pwd(ctx.block_id) }))
end

-- ctrl+a i ----------------------------------------------------------------------

local function go_to(ctx)
  local typed = rex.ui.input({ title = "Go to a session, window or block id", placeholder = "block:… or the end of an id", confirm = "Go" })
  local id = ids.clean_id(typed)
  if not id then
    return
  end
  local query = { context = { block_id = ctx.block_id, session_id = ctx.session_id }, kinds = { "session", "window", "block" }, queries = { id } }
  local result = must(rex.call("target.resolve", query)).results[1]
  if result.status ~= "resolved" and id:match("^block:") then
    -- A block of another session: its full id names that session.
    query.kinds, query.scope = { "block" }, { session = id }
    result = must(rex.call("target.resolve", query)).results[1]
  end
  if result.status ~= "resolved" then
    error(id .. ": " .. (result.reason ~= "" and result.reason or result.status), 0)
  end
  local target = result.target
  if target.session_id ~= ctx.session_id then
    rex.client.queue("session.select", { session_id = target.session_id })
  end
  if target.kind == "block" then
    must(rex.session.focus_block({ session_id = target.session_id, block_id = target.block_id }))
  elseif target.kind == "window" then
    must(rex.session.focus_window({ session_id = target.session_id, window_id = target.window_id }))
  end
end

function actions.terminal_max_ids(ctx)
  local view = rex.session.view({})
  local status = rex.block.call(TERMINAL, "program_status", { block_id = ctx.block_id })
  local rows = ids.id_rows(ctx, view, status, block_pwd(ctx.block_id))
  local items, values = {}, {}
  for _, row in ipairs(rows) do
    values[row[1]] = row[2]
    items[#items + 1] = { id = row[1], title = row[1] .. "  " .. row[2], subtitle = row[3] ~= "" and row[3] or nil, icon = "tag" }
  end
  values["all"] = ids.all_line(rows)
  items[#items + 1] = { id = "all", title = "All", subtitle = values["all"], icon = "tag" }
  items[#items + 1] = { id = "go", title = "Go to…", subtitle = "a typed session, window or block id", icon = "link" }
  local choice = rex.ui.pick({ title = "Ids: choose one to copy", items = items })
  if choice == nil then
    return
  end
  if choice == "go" then
    return go_to(ctx)
  end
  copy(values[choice])
end

-- ctrl+a o ----------------------------------------------------------------------

-- The paths among `paths` that are files on this machine, in one command.
local function existing_files(paths)
  local argv = { "sh", "-c", 'for p; do [ -f "$p" ] && printf "%s\\n" "$p"; done; exit 0', "sh" }
  for path in pairs(paths) do
    argv[#argv + 1] = path
  end
  local found = {}
  local r = rex.exec(argv, { timeout = 10 })
  for line in ((r and r.stdout) or ""):gmatch("[^\n]+") do
    found[line] = true
  end
  return found
end

local function nvim_socket(process)
  local r = rex.exec({ "sh", "-c", links.FIND_SOCKET, "sh", tostring(process.foreground.pid) }, { timeout = 5 })
  return r and r.ok and trim(r.stdout) or nil
end

-- {block_id, socket} of the first Neovim in the session, first window first.
local function find_editor(view)
  local editor
  each_block(view, function(_, block)
    if block.creator_name == TERMINAL then
      local process = rex.block.call(TERMINAL, "process", { block_id = block.block_id })
      if links.is_nvim(process) then
        local socket = nvim_socket(process)
        if socket and socket ~= "" then
          editor = { block_id = block.block_id, socket = socket, program = links.nvim_program(process) }
          return true
        end
      end
    end
  end)
  return editor
end

function actions.terminal_max_links(ctx)
  if ctx.server then
    error("Open file: sessions on another host are not supported yet", 0)
  end
  local screen = must(links.read_tail(function(method, args)
    args.block_id = ctx.block_id
    return rex.block.call(TERMINAL, method, args)
  end, links.TAIL_BYTES, 65536))
  local text = links.tail(screen, links.SCAN_LINES)
  local pwd, home = block_pwd(ctx.block_id), os.getenv("HOME")
  local candidates = {}
  links.find_links(text, pwd, function(path)
    candidates[path] = true
    return false
  end, home)
  local files = next(candidates) and existing_files(candidates) or {}
  local found = links.find_links(text, pwd, function(path)
    return files[path] == true
  end, home)
  if #found == 0 then
    error("Open file: no existing file path in this pane", 0)
  end
  local link = found[1]
  if #found > 1 then
    local items = {}
    for i, l in ipairs(found) do
      items[i] = { id = tostring(i), title = l.text, subtitle = l.path, icon = "document" }
    end
    local choice = rex.ui.pick({ title = "Open in Neovim", placeholder = "filter files", items = items })
    if choice == nil then
      return
    end
    link = found[tonumber(choice)]
  end
  local editor = find_editor(rex.session.view({}))
  if editor then
    local sent = rex.exec({ editor.program, "--server", editor.socket, "--remote-send", links.open_keys(link) }, { timeout = 5 })
    if sent and sent.ok then
      must(rex.session.focus_block({ block_id = editor.block_id }))
      return
    end
  end
  new_window("editor", { command = links.nvim_argv(link), cwd = pwd })
end

-- ctrl+a G ----------------------------------------------------------------------

function actions.terminal_max_worktree(ctx)
  if ctx.server then
    error("New worktree: sessions on another host are not supported yet", 0)
  end
  local branch = rex.ui.input({ title = "New worktree", placeholder = "branch name", confirm = "Create worktree" })
  if branch == nil then
    return
  end
  branch = trim(branch)
  if not worktree.slug(branch) then
    error("New worktree: type a branch name with a letter or digit", 0)
  end
  -- rex.exec.session is not in Rex 1.0.1, so git runs here, in the pane's folder.
  local cwd = block_pwd(ctx.block_id)
  if not cwd then
    error("New worktree: this pane has no folder", 0)
  end
  local r = must(rex.exec(worktree.argv(branch), { cwd = cwd, timeout = 25 }))
  local output = (r.stdout or "") .. (r.stderr or "")
  local dir = worktree.parse_dir(output)
  if not r.ok or not dir then
    error("New worktree: " .. links.tail(trim(output), 3), 0)
  end
  new_window(branch, { cwd = dir })
end

-- ctrl+a y / u / shift+y ----------------------------------------------------------

local function run_accept(command, block)
  local r, err = rex.exec(accept.argv(DIR, command, block), { env = accept.env(os.getenv("HOME") or ""), timeout = 20 })
  if r == nil then
    error("auto-accept: " .. tostring(err), 0)
  end
  if not r.ok then
    error(accept.message(r), 0)
  end
  return { message = accept.message(r) }
end

-- A pane in a session on another host: that host's Rex server runs its own action.
local function on_host(ctx, name)
  local remote = rex.server(ctx.server)
  local result, err = remote.call("client.action", accept.forward(name, ctx))
  if result == nil then
    error("auto-accept on " .. ctx.server .. ": " .. tostring(err), 0)
  end
  return result
end

function actions.terminal_max_accept(ctx)
  if ctx.server then
    return on_host(ctx, "terminal_max_accept")
  end
  return run_accept("accept", ctx.block_id)
end

function actions.terminal_max_accept_permissions(ctx)
  if ctx.server then
    return on_host(ctx, "terminal_max_accept_permissions")
  end
  return run_accept("permissions", ctx.block_id)
end

-- Off on this machine, and on the host of the session it was pressed in.
function actions.terminal_max_accept_off_all(ctx)
  local result = run_accept("off-all")
  if ctx.server then
    on_host(ctx, "terminal_max_accept_off_all")
  end
  return result
end

-- ctrl+a r ----------------------------------------------------------------------

-- Every window of every session on this server, with each terminal's program.
local function all_windows()
  local windows = {}
  local listing = must(rex.call("session.list", {}))
  for _, session in ipairs(listing.sessions or {}) do
    local view = rex.session.view({ session_id = session.session_id })
    for _, window in ipairs((view and view.windows) or {}) do
      local entry = { session_id = session.session_id, window_id = window.window_id, label = window.label, blocks = {} }
      for _, layer in ipairs(window.layers or {}) do
        for _, block in ipairs(layer.blocks or {}) do
          if block.creator_name == TERMINAL then
            -- rex.block is not callable in Rex 1.0.1; the session is passed for blocks of
            -- other sessions.
            local process = rex.block.call(TERMINAL, "process", { block_id = block.block_id, session_id = session.session_id })
            local fg = process and process.foreground or {}
            entry.blocks[#entry.blocks + 1] = { block_id = block.block_id, argv0 = fg.argv0 or fg.name }
          end
        end
      end
      windows[#windows + 1] = entry
    end
  end
  return windows
end

local function window_of(windows, block_id)
  for _, window in ipairs(windows) do
    for _, block in ipairs(window.blocks) do
      if block.block_id == block_id then
        return window.window_id
      end
    end
  end
  return nil
end

function actions.terminal_max_restore(ctx)
  if ctx.server then
    return on_host(ctx, "terminal_max_restore")
  end
  local windows = all_windows()
  local current = window_of(windows, ctx.block_id)
  local candidates = restore.candidates(windows, current)
  local names = {}
  for i, c in ipairs(candidates) do
    names[i] = c.name
  end
  if #names == 0 then
    error("Restore: no named tab with a shell and no Claude running", 0)
  end
  local r, err = rex.exec(restore.sessions_argv(DIR, names), { timeout = 25 })
  if r == nil or not r.ok then
    error("Restore: could not read Claude sessions: " .. tostring(err or (r and r.stderr)), 0)
  end
  local rows = restore.restorable(candidates, must(rex.json.decode(r.stdout)))
  if #rows == 0 then
    error("Restore: no tab is named like a Claude session", 0)
  end
  local chosen = rex.ui.pick({
    title = "Restore Claude sessions", placeholder = "filter tabs", multiple = true, confirm = "Restore",
    items = restore.items(rows, current),
  })
  if chosen == nil then
    return
  end
  local wanted, restored = {}, {}
  for _, id in ipairs(chosen) do
    wanted[id] = true
  end
  for _, row in ipairs(rows) do
    if wanted[row.window_id] then
      must(rex.block.call(TERMINAL, "write", {
        block_id = row.block_id, session_id = row.session_id, data = restore.resume_command(row) .. "\r",
      }))
      restored[#restored + 1] = row.name
    end
  end
  return { restored = restored }
end

-- ctrl+a ? ----------------------------------------------------------------------

local bindings = prefix.load()

function actions.terminal_max_help(ctx)
  local key = rex.ui.pick({ title = "ctrl+a keys", placeholder = "filter keys", items = prefix.help_items(bindings) })
  if key == nil then
    return
  end
  local binding = prefix.find(bindings, key)
  if prefix.is_lua(binding) then
    -- Called directly, not through rex.invoke, so its own prompts still work.
    return actions[binding.action](ctx, binding.args or {})
  end
  rex.client.queue(binding.action, binding.args)
end

-- Palette entries and keys --------------------------------------------------------

local TITLES = {
  terminal_max_claude = { "TM: New Claude Tab…", "Name a tab and its Claude session, then pick the account" },
  terminal_max_ids = { "TM: Ids of This Pane…", "Copy the session, window, block or client id, or go to a typed id" },
  terminal_max_links = { "TM: Open File from Pane in Neovim…", "Open a path shown in this pane in the session's Neovim" },
  terminal_max_worktree = { "TM: New Git Worktree…", "Add a worktree for a branch and open it in a new window" },
  terminal_max_help = { "TM: Ctrl+A Keys…", "List the ctrl+a keys and run one" },
  terminal_max_restore = { "TM: Restore Claude Sessions…", "Resume Claude in tabs named like a Claude session whose Claude is gone" },
  terminal_max_accept = { "TM: Auto-Accept: Toggle This Pane ⚡", "Answer every dialog in this pane (the terminal-max supervisor answers)" },
  terminal_max_accept_permissions = { "TM: Auto-Accept: Toggle Permissions Only 🔐", "Answer permission prompts in this pane, leave questions" },
  terminal_max_accept_off_all = { "TM: Auto-Accept: Off Everywhere", "Disarm every Rex pane and Herdr terminal" },
}

for name, title in pairs(TITLES) do
  rex.action({
    name = name,
    title = title[1],
    description = title[2],
    category = CATEGORY,
    keywords = "terminal-max tm herdr",
    run = actions[name],
  })
end

for _, binding in ipairs(prefix.unbound(bindings, rex.bindings())) do
  rex.bind(binding.key, binding.action, binding.args)
end
