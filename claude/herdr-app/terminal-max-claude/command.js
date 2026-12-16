// The new tab's command. No imports, so Node can test it.

/**
 * Python run in the new tab before Claude starts: queues the name as typed input on the
 * tab's terminal (TIOCSTI), so Claude opens with it in the prompt, not sent. Echo is off
 * while queueing, so the shell does not print it. Control characters are dropped. Any
 * failure (no terminal, TIOCSTI refused as on Linux 6.2+) leaves the prompt empty.
 */
export const PREFILL = `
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
`;

/**
 * argv for the tab: `<alias> -n <name>` with the name prefilled in Claude's prompt.
 * The aliases are zsh functions, so it runs in an interactive zsh. The name reaches the
 * script as $1 (the code as $2), so it is never parsed as shell.
 */
export function launchArgv(alias, name) {
  if (!name) return ["zsh", "-ic", alias];
  const script = `python3 -c "$2" "$1" 2>/dev/null; ${alias} -n "$1"`;
  return ["zsh", "-ic", script, "terminal-max-claude", name, PREFILL];
}
