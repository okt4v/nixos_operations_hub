-- pal: the current palette's own colours (~/.config/pal/current/nvim.lua, written by `theme`),
-- for palettes that say nvim=pal (config/palette/midnight).
local ok, colors = pcall(dofile, vim.fn.expand("~/.config/pal/current/nvim.lua"))
if not ok or type(colors) ~= "table" then
  vim.cmd.colorscheme("habamax")
  return
end
require("aether").load({ name = "pal", colors = colors })
