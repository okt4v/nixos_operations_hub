-- Follow the system palette (~/.config/pal/current, flipped by `theme`): its kind, and the
-- colour scheme it names (a palette's nvim=; pal is one built from its own colours).
local function read(name)
  local f = io.open(vim.fn.expand("~/.config/pal/current/" .. name))
  if not f then return nil end
  local v = f:read("*l")
  f:close()
  return v ~= "" and v or nil
end
return function()
  local kind = read("kind") or "dark"
  vim.o.background = kind
  local scheme = read("nvim") or (kind == "light" and "catppuccin-latte" or "blackorange")
  if not pcall(vim.cmd.colorscheme, scheme) then
    vim.cmd.colorscheme(kind == "light" and "catppuccin-latte" or "blackorange")
  end
end
