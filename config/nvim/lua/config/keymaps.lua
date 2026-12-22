local map = vim.keymap.set

-- :Hub [recipe] — run a hub recipe (no argument: the menu) in a split
vim.api.nvim_create_user_command("Hub", function(o)
  vim.cmd("botright split | terminal hub " .. o.args)
  vim.cmd.startinsert()
end, { nargs = "*" })
-- <leader>o: ophub (<leader>h is git hunks; <leader>hs here used to hide Stage hunk)
map("n", "<leader>oh", "<cmd>Hub<cr>", { desc = "Hub menu" })
map("n", "<leader>os", "<cmd>botright split | terminal pj -s<cr>i", { desc = "Set project status" })
map("n", "<leader>oc", function()
  vim.ui.input({ prompt = "capture> " }, function(text)
    if text and text ~= "" then vim.fn.system({ "cap", text }) end
  end)
end, { desc = "Quick capture" })

-- <leader>ov: an older version of this file from the hourly snapshots (bin/restore), read only beside it as a diff:
-- `do` / `:diffget` takes a change over, `q` in the old one closes the diff
map("n", "<leader>ov", function()
  local file = vim.api.nvim_buf_get_name(0)
  if file == "" then return vim.notify("not a file", vim.log.levels.WARN) end
  local out = vim.system({ "restore", "versions", file }, { text = true }):wait()
  local rows = vim.split(vim.trim(out.stdout or ""), "\n", { trimempty = true })
  if out.code ~= 0 or #rows == 0 then
    return vim.notify(out.code ~= 0 and vim.trim(out.stderr or "") or "no older version in the snapshots", vim.log.levels.WARN)
  end
  vim.ui.select(rows, {
    prompt = "Older version",
    format_item = function(r) local n, when, size = unpack(vim.split(r, "\t")); return when .. "  (" .. size .. ")  #" .. n end,
  }, function(r)
    if not r then return end
    local p = vim.system({ "restore", "path", file, vim.split(r, "\t")[1] }, { text = true }):wait()
    if p.code ~= 0 then return vim.notify(vim.trim(p.stderr or ""), vim.log.levels.ERROR) end
    local ft, cur = vim.bo.filetype, vim.api.nvim_get_current_win()
    vim.cmd("diffthis | leftabove vsplit " .. vim.fn.fnameescape(vim.trim(p.stdout)))
    vim.bo.readonly, vim.bo.modifiable, vim.bo.filetype, vim.bo.bufhidden = true, false, ft, "wipe"
    vim.cmd("diffthis")
    vim.keymap.set("n", "q", function()
      vim.cmd("close")
      if vim.api.nvim_win_is_valid(cur) then vim.api.nvim_win_call(cur, function() vim.cmd("diffoff") end) end
    end, { buffer = true, desc = "Close the old version" })
  end)
end, { desc = "Older version (snapshots)" })

-- :Ask <question> — local model (bin/ask) in a split
vim.api.nvim_create_user_command("Ask", function(o)
  vim.cmd("split | terminal ask " .. vim.fn.shellescape(o.args))
end, { nargs = "+" })

-- Window navigation
-- Ctrl+hjkl: the next split, and past the last one the next tmux pane
local function navigate(key, flag)
  return function()
    local from = vim.fn.winnr()
    vim.cmd.wincmd(key)
    if vim.fn.winnr() == from and vim.env.TMUX then
      vim.system({ "tmux", "select-pane", "-t", vim.env.TMUX_PANE, flag })
    end
  end
end
local sides = { h = "-L", j = "-D", k = "-U", l = "-R" }
for key, flag in pairs(sides) do
  map("n", "<C-" .. key .. ">", navigate(key, flag))
end
-- the file browser (`nvim .`) has its own Ctrl+h and Ctrl+l: ours win
vim.api.nvim_create_autocmd("FileType", {
  pattern = "netrw",
  callback = function(ev)
    vim.schedule(function()
      for key, flag in pairs(sides) do
        vim.keymap.set("n", "<C-" .. key .. ">", navigate(key, flag), { buffer = ev.buf })
      end
    end)
  end,
})

-- File explorer
map("n", "<leader>e", vim.cmd.Ex, { desc = "File explorer" })

-- Better indenting in visual mode
map("v", "<", "<gv")
map("v", ">", ">gv")

-- Move lines
map("n", "<A-j>", ":m .+1<CR>==", { silent = true })
map("n", "<A-k>", ":m .-2<CR>==", { silent = true })
map("v", "<A-j>", ":m '>+1<CR>gv=gv", { silent = true })
map("v", "<A-k>", ":m '<-2<CR>gv=gv", { silent = true })

-- Diagnostics (no brackets — German keyboard friendly)
map("n", "<leader>dj", function() vim.diagnostic.jump({ count = 1 }) end,  { desc = "Next diagnostic" })
map("n", "<leader>dk", function() vim.diagnostic.jump({ count = -1 }) end, { desc = "Prev diagnostic" })
map("n", "<leader>dd", vim.diagnostic.open_float, { desc = "Diagnostic float" })

-- Clear search highlight
map("n", "<Esc>", "<cmd>nohlsearch<CR>")

-- Spelling on/off (prose files start with it on: config/autocmds.lua)
map("n", "<leader>us", function() vim.opt_local.spell = not vim.wo.spell end, { desc = "Toggle spelling" })
map("n", "<leader>uw", function() vim.opt_local.wrap = not vim.wo.wrap end, { desc = "Toggle wrap" })

-- Buffer navigation
map("n", "<S-h>", ":bprevious<CR>", { silent = true, desc = "Prev buffer" })
map("n", "<S-l>", ":bnext<CR>", { silent = true, desc = "Next buffer" })
