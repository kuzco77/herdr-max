local t = require("lib")

-- Every rex.<name>... function init.lua calls must exist in this Rex. rex.session.<m>
-- and rex.client.<m> accept any name, so only their tables are checked.
t.test("init.lua calls only Rex functions this Rex has", function()
  local source = t.read("rex/terminal_max/init.lua")
  local missing = {}
  for path in source:gmatch("rex%.([%w_%.]+)%s*[%(%{]") do
    local value, ok = rex, true
    for part in path:gmatch("[^.]+") do
      if type(value) ~= "table" and type(value) ~= "userdata" then
        ok = false
        break
      end
      local found, v = pcall(function()
        return value[part]
      end)
      value = found and v or nil
      if value == nil then
        ok = false
        break
      end
      if part == "session" or part == "client" then
        break
      end
    end
    if not ok then
      missing[#missing + 1] = "rex." .. path
    end
  end
  t.eq(missing, {})
end)
