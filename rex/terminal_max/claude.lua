-- ctrl+a c: a new window running Claude, named like the session it starts. Pure
-- functions here; the action is in init.lua. Ported from
-- claude/herdr-app/terminal-max-claude/command.js.

local M = {}

M.ACCOUNTS = { "claude", "clj", "cls", "cld" }
M.DEFAULT_NAME = "claude"

-- Python run in the new window before Claude starts: queues the name as typed input
-- (TIOCSTI), so Claude opens with it in the prompt, not sent. Echo is off while
-- queueing. Control characters are dropped; any failure leaves the prompt empty.
M.PREFILL = [[

import fcntl, sys, termios
text = "".join(c for c in sys.argv[1] if c.isprintable()).encode()
try:
    attrs = termios.tcgetattr(0)
    quiet = attrs[:]
    quiet[3] &= ~termios.ECHO
    termios.tcsetattr(0, termios.TCSANOW, quiet)
    try:
        for b in text:
            fcntl.ioctl(0, termios.TIOCSTI, bytes([b]))
    finally:
        termios.tcsetattr(0, termios.TCSANOW, attrs)
except (OSError, termios.error):
    pass
]]

-- argv for the window: `<alias> -n <name>` with the name prefilled. The aliases are zsh
-- functions, so it runs in an interactive zsh; the name reaches the script as $1, so it
-- is never parsed as shell. When Claude exits, the window becomes an interactive zsh, so
-- Rex does not close the tab and ctrl+a r finds a shell to resume in.
M.KEEP_SHELL = "; exec zsh -i"

function M.launch_argv(alias, name)
  if not name or name == "" then
    return { "zsh", "-ic", alias .. M.KEEP_SHELL }
  end
  local script = 'python3 -c "$2" "$1" 2>/dev/null; ' .. alias .. ' -n "$1"' .. M.KEEP_SHELL
  return { "zsh", "-ic", script, "terminal-max-claude", name, M.PREFILL }
end

function M.tab_name(name)
  local trimmed = (name or ""):gsub("^%s+", ""):gsub("%s+$", "")
  return trimmed ~= "" and trimmed or M.DEFAULT_NAME
end

-- The client action that shows the new window, with its arguments, or nil. The app
-- looks a session_id up on the server that ran the action, this Mac's, so a session on
-- another host (ctx.server) would not be found there; client.tab.goto needs no id and
-- acts on the session the key was pressed in. windows: the session's, in tab order.
function M.show_action(ctx, window_id, windows)
  if not ctx.client_id or not window_id then
    return nil
  end
  if not ctx.server then
    return "session.select", { session_id = ctx.session_id, window_id = window_id }
  end
  for i, window in ipairs(windows or {}) do
    if window.window_id == window_id then
      return "client.tab.goto", { index = i }
    end
  end
  return nil
end

return M
