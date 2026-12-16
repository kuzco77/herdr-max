local t = require("lib")
local links = require("terminal_max.links")

local FILES = {
  ["/repo/README.md"] = true,
  ["/repo/src/app.py"] = true,
  ["/repo/a b.txt"] = true,
  ["/etc/hosts"] = true,
  ["/home/me/notes.md"] = true,
}
local function exists(path)
  return FILES[path] == true
end
local function paths(found)
  local out = {}
  for i, link in ipairs(found) do
    out[i] = link.path .. ":" .. tostring(link.line) .. ":" .. tostring(link.column)
  end
  return out
end

t.test("relative path with line resolves against pwd", function()
  local found = links.find_links("see README.md:20 for details", "/repo", exists)
  t.eq(found, { { path = "/repo/README.md", line = 20, text = "README.md:20" } })
end)

t.test("line and column", function()
  t.eq(paths(links.find_links("src/app.py:12:5: E501 line too long", "/repo", exists)), { "/repo/src/app.py:12:5" })
end)

t.test("absolute and home paths", function()
  local found = links.find_links("/etc/hosts and ~/notes.md:3", "/repo", exists, "/home/me")
  t.eq(paths(found), { "/home/me/notes.md:3:nil", "/etc/hosts:nil:nil" })
end)

t.test("newest first: bottom line, then right to left", function()
  local text = "src/app.py:1\nREADME.md:2 /etc/hosts\n"
  t.eq(paths(links.find_links(text, "/repo", exists)), { "/etc/hosts:nil:nil", "/repo/README.md:2:nil", "/repo/src/app.py:1:nil" })
end)

t.test("duplicates keep the newest", function()
  local text = "README.md:2\nsrc/app.py\nREADME.md:2\n"
  t.eq(paths(links.find_links(text, "/repo", exists)), { "/repo/README.md:2:nil", "/repo/src/app.py:nil:nil" })
end)

t.test("same file at another line is another link", function()
  t.eq(#links.find_links("README.md:2 README.md:9", "/repo", exists), 2)
end)

t.test("missing files, urls and punctuation", function()
  local text = "(src/app.py:4), nope.py:1 https://example.com/README.md 'README.md'."
  t.eq(paths(links.find_links(text, "/repo", exists)), { "/repo/README.md:nil:nil", "/repo/src/app.py:4:nil" })
end)

t.test("dot segments are normalized", function()
  t.eq(paths(links.find_links("./src/../README.md", "/repo", exists)), { "/repo/README.md:nil:nil" })
end)

t.test("pwd with trailing slash", function()
  t.eq(paths(links.find_links("README.md", "/repo/", exists)), { "/repo/README.md:nil:nil" })
end)

t.test("no pwd keeps only absolute paths", function()
  t.eq(paths(links.find_links("README.md /etc/hosts", nil, exists)), { "/etc/hosts:nil:nil" })
end)

t.test("tail keeps the last lines", function()
  t.eq(links.tail("a\nb\nc\nd\n", 2), "c\nd")
  t.eq(links.tail("a\nb", 5), "a\nb")
end)

t.test("pwd_from_url decodes a file url", function()
  t.eq(links.pwd_from_url("file://host.local/Users/me/My%20Dir"), "/Users/me/My Dir")
  t.eq(links.pwd_from_url("file:///tmp"), "/tmp")
  t.eq(links.pwd_from_url(nil), nil)
  t.eq(links.pwd_from_url("/plain/path"), "/plain/path")
end)

t.test("is_nvim reads the foreground process", function()
  t.ok(links.is_nvim({ foreground = { name = "nvim", argv0 = "nvim" } }))
  t.ok(links.is_nvim({ foreground = { name = "nvim-0.12", argv0 = "nvim" } }))
  t.ok(not links.is_nvim({ foreground = { name = "zsh", argv0 = "-zsh" } }))
  t.ok(not links.is_nvim({}))
end)

t.test("open_keys and nvim_argv match the Herdr mod", function()
  t.eq(links.open_keys({ path = "/r/it's <x>.md", line = 3 }),
    "<C-\\><C-N>:execute 'edit' fnameescape('/r/it''s <lt>x>.md') | call cursor(3,1) | normal! zz<CR>")
  t.eq(links.open_keys({ path = "/r/a.md" }), "<C-\\><C-N>:execute 'edit' fnameescape('/r/a.md')<CR>")
  t.eq(links.nvim_argv({ path = "/r/a.md", line = 4, column = 2 }), { "nvim", "+call cursor(4,2)", "/r/a.md" })
  t.eq(links.nvim_argv({ path = "/r/a.md" }), { "nvim", "/r/a.md" })
end)

t.test("FIND_SOCKET is the Herdr mod's script", function()
  local js = t.read("nvim/herdr-app/terminal-max-nvim/open.js")
  local body = js:match("FIND_SOCKET = `(.-)`;")
  t.eq(links.FIND_SOCKET, (body:gsub("\\%$", "$")))
end)

t.test("nvim_program uses the running Neovim's own path", function()
  t.eq(links.nvim_program({ foreground = { name = "nvim", path = "/opt/homebrew/Cellar/neovim/0.12.3/bin/nvim" } }),
    "/opt/homebrew/Cellar/neovim/0.12.3/bin/nvim")
  t.eq(links.nvim_program({ foreground = { name = "nvim" } }), "nvim")
end)

t.test("read_tail reads only the end of a long scrollback", function()
  local whole = {}
  for i = 1, 1000 do
    whole[i] = "line " .. i
  end
  local text = table.concat(whole, "\n")
  local calls = {}
  local function call(method, args)
    calls[#calls + 1] = method .. "@" .. tostring(args.offset)
    if method == "format" then
      return { content = text:sub(1, args.max_bytes), id = 7, total = #text }
    end
    t.eq(args.id, 7)
    local part = text:sub(args.offset + 1, args.offset + 100)
    return { data = part, id = 7, total = #text, eof = args.offset + #part >= #text }
  end
  local tail = links.read_tail(call, 300, 50)
  t.ok(#tail <= 300, "at most the wanted bytes")
  t.ok(tail:find("line 1000$"), "ends with the last line")
  t.ok(tail:match("^line %d+\n"), "starts at a whole line")
  t.eq(calls[2], "blob_read@" .. (#text - 300))
end)

t.test("read_tail returns a short scrollback whole", function()
  local function call(method)
    t.eq(method, "format")
    return { content = "a\nb", total = 3 }
  end
  t.eq(links.read_tail(call, 300, 50), "a\nb")
end)
