import { test } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { PREFILL, launchArgv } from "../../herdr-app/terminal-max-claude/command.js";

test("empty name runs the alias alone, no prefill", () => {
  assert.deepEqual(launchArgv("clj", ""), ["zsh", "-ic", "clj"]);
});

test("name is passed as an argument, never spliced into the command", () => {
  const name = `it's "$(rm -rf ~)" ; x`;
  const argv = launchArgv("cls", name);
  assert.deepEqual(argv.slice(0, 2), ["zsh", "-ic"]);
  assert.ok(!argv[2].includes(name));
  assert.equal(argv[4], name);
  assert.equal(argv[5], PREFILL);
});

test("the shell hands the name to the prefill and to the alias -n", () => {
  const argv = launchArgv("cls", `it's "a" $HOME`);
  const script = argv[2]
    .replace('python3 -c "$2" "$1" 2>/dev/null', 'printf "prefill<%s>\\n" "$1"')
    .replace("cls -n", 'printf "name<%s>\\n"');
  const out = execFileSync("zsh", ["-fc", script, ...argv.slice(3)], { encoding: "utf8" });
  assert.equal(out, `prefill<it's "a" $HOME>\nname<it's "a" $HOME>\n`);
});

test("prefill without a terminal exits quietly", () => {
  execFileSync("python3", ["-c", PREFILL, "name"], { stdio: ["ignore", "pipe", "pipe"] });
});
