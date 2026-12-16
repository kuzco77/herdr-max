import { test } from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { FIND_SOCKET, editorPanes, nvimArgv, openKeys, fileLinksMode, systemOpenCommand } from "../../herdr-app/terminal-max-nvim/open.js";

const SPACE = {
  id: "sp1",
  tabs: [
    { id: "tb2", index: 2 },
    { id: "tb1", index: 1 },
  ],
};
const pane = (id, tab, key, terminal = `t-${id}`) => ({ pane: id, tab, terminal, program: { key } });

test("editorPanes keeps Neovim panes of the space, first tab first", () => {
  const panes = [
    pane("p1", "tb2", "nvim"),
    pane("p2", "tb1", "shell"),
    pane("p3", "tb1", "nvim"),
    pane("p4", "other-space-tab", "nvim"),
    pane("p5", "tb1", "nvim", null),
  ];
  assert.deepEqual(
    editorPanes(SPACE, panes).map((p) => p.pane),
    ["p3", "p1"],
  );
});

test("editorPanes finds nothing without Neovim", () => {
  assert.deepEqual(editorPanes(SPACE, [pane("p2", "tb1", "shell")]), []);
});

test("fileLinksMode reads the file_links option and defaults to nvim", () => {
  assert.equal(fileLinksMode({ file_links: "nvim" }), "nvim");
  assert.equal(fileLinksMode({ file_links: "system" }), "system");
  assert.equal(fileLinksMode({ file_links: "ask" }), "ask");
  assert.equal(fileLinksMode({}), "nvim");
  assert.equal(fileLinksMode({ file_links: "bogus" }), "nvim");
});

test("systemOpenCommand uses each platform's default-app opener", () => {
  assert.deepEqual(systemOpenCommand("macos", "/a b.ts"), ["open", ["/a b.ts"]]);
  assert.deepEqual(systemOpenCommand("linux", "/a.ts"), ["xdg-open", ["/a.ts"]]);
  assert.deepEqual(systemOpenCommand("windows", "C:\\a.ts"), ["cmd", ["/c", "start", "", "C:\\a.ts"]]);
});

test("openKeys leaves any mode, opens the file and jumps to line and column", () => {
  assert.equal(
    openKeys({ path: "/repo/a.ts", line: 42, column: 7 }),
    "<C-\\><C-N>:execute 'edit' fnameescape('/repo/a.ts') | call cursor(42,7) | normal! zz<CR>",
  );
});

test("openKeys defaults the column to 1 and skips the jump without a line", () => {
  assert.match(openKeys({ path: "/a", line: 3 }), /call cursor\(3,1\)/);
  assert.equal(openKeys({ path: "/a" }), "<C-\\><C-N>:execute 'edit' fnameescape('/a')<CR>");
});

test("openKeys escapes quotes for Vim and < for key notation", () => {
  assert.equal(
    openKeys({ path: "/it's <CR>.txt" }),
    "<C-\\><C-N>:execute 'edit' fnameescape('/it''s <lt>CR>.txt')<CR>",
  );
});

test("nvimArgv starts on the file at line and column", () => {
  assert.deepEqual(nvimArgv({ path: "/a.ts", line: 5, column: 2 }), ["nvim", "+call cursor(5,2)", "/a.ts"]);
  assert.deepEqual(nvimArgv({ path: "/a.ts" }), ["nvim", "/a.ts"]);
});

function findSocket(tmp, pid) {
  return spawnSync("sh", ["-c", FIND_SOCKET, "sh", String(pid)], {
    env: { PATH: process.env.PATH, TMPDIR: `${tmp}/`, USER: "tester" },
    encoding: "utf8",
  });
}

test("FIND_SOCKET prints the socket named after the pid and fails without one", async () => {
  const tmp = mkdtempSync(join(tmpdir(), "tmn-")); // short: macOS caps socket paths at 103 bytes
  try {
    const dir = join(tmp, "nvim.tester", "Ab12Cd");
    mkdirSync(dir, { recursive: true });
    writeFileSync(join(dir, `nvim.${process.pid + 1}.0`), "not a socket");
    assert.equal(findSocket(tmp, process.pid + 1).status, 1);

    const socket = join(dir, `nvim.${process.pid}.0`);
    const server = createServer();
    await new Promise((resolve) => server.listen(socket, resolve));
    try {
      const found = findSocket(tmp, process.pid);
      assert.equal(found.status, 0);
      assert.equal(found.stdout.trim(), socket);
    } finally {
      server.close();
    }
  } finally {
    rmSync(tmp, { recursive: true, force: true });
  }
});
