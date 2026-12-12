// How the pane header reads, matching Herdr's shipped sheet-pane header (0.1.19+).
// No imports, so Node can test it.

/** `cwd` with the home folder as "~", then " · <branch>" when there is one. */
export function folderLabel(cwd, home, branch = null) {
  if (!cwd) return "";
  const folder = cwd === home ? "~" : cwd.startsWith(home + "/") ? "~" + cwd.slice(home.length) : cwd;
  return branch ? `${folder} · ${branch}` : folder;
}

/** The pane's given name, else its agent or shell, else the program's title, else the program. */
export function paneName(p) {
  // A program that sets no title leaves the terminal's address ("t16"): that isn't a name.
  const title = p.title && p.title !== p.terminal && !/^t\d+$/.test(p.title) ? p.title : null;
  return p.name || ((p.program?.agent || p.program?.shell) && p.program.name) || title || p.program?.name || "terminal";
}

/** The theme with every ink color swapped for black or white, whichever reads better on `background` (#rrggbb). */
export function programInk(theme, background) {
  const rgb = [1, 3, 5].map((i) => parseInt(background.slice(i, i + 2), 16));
  const linear = (channel) => {
    const srgb = channel / 255;
    return srgb <= 0.04045 ? srgb / 12.92 : ((srgb + 0.055) / 1.055) ** 2.4;
  };
  const light = 0.2126 * linear(rgb[0]) + 0.7152 * linear(rgb[1]) + 0.0722 * linear(rgb[2]);
  const ink = (light + 0.05) / 0.05 >= 1.05 / (light + 0.05) ? 0 : 255;
  const mix = (weight) => "#" + rgb.map((channel) => Math.round(channel + (ink - channel) * weight).toString(16).padStart(2, "0")).join("");
  const foreground = mix(1);
  return {
    ...theme, foreground, muted: foreground, dim: mix(0.78), hover: mix(0.12),
    accent: foreground, working: foreground, blocked: foreground, done: foreground,
  };
}
