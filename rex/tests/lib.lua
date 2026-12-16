-- A tiny test library: t.test(name, fn), t.eq(got, want), t.ok(value).

local M = { passed = 0, failed = 0 }
M.repo = debug.getinfo(1, "S").source:match("^@?(.*/)") .. "../../"

local function show(value, indent)
  indent = indent or ""
  if type(value) == "string" then
    return string.format("%q", value)
  end
  if type(value) ~= "table" then
    return tostring(value)
  end
  local keys = {}
  for k in pairs(value) do
    keys[#keys + 1] = k
  end
  table.sort(keys, function(a, b)
    return tostring(a) < tostring(b)
  end)
  local parts = {}
  for _, k in ipairs(keys) do
    parts[#parts + 1] = indent .. "  " .. tostring(k) .. " = " .. show(value[k], indent .. "  ")
  end
  return "{\n" .. table.concat(parts, ",\n") .. "\n" .. indent .. "}"
end

local function same(a, b)
  if type(a) ~= type(b) then
    return false
  end
  if type(a) ~= "table" then
    return a == b
  end
  for k, v in pairs(a) do
    if not same(v, b[k]) then
      return false
    end
  end
  for k in pairs(b) do
    if a[k] == nil then
      return false
    end
  end
  return true
end

function M.eq(got, want, what)
  if not same(got, want) then
    error((what and (what .. ": ") or "") .. "got " .. show(got) .. "\nwant " .. show(want), 2)
  end
end

function M.ok(value, what)
  if not value then
    error("expected a true value" .. (what and (": " .. what) or ""), 2)
  end
end

function M.file(name)
  M.current = name
end

function M.test(name, fn)
  local ok, err = pcall(fn)
  if ok then
    M.passed = M.passed + 1
  else
    M.failed = M.failed + 1
    print("FAIL " .. M.current .. ": " .. name .. "\n  " .. tostring(err):gsub("\n", "\n  "))
  end
end

function M.read(path)
  local f = assert(io.open(M.repo .. path))
  local text = f:read("*a")
  f:close()
  return text
end

function M.report()
  print(string.format("%d passed, %d failed", M.passed, M.failed))
  return M.failed
end

return M
