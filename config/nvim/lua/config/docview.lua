-- Typst and Markdown as you edit them, the way vimtex does LaTeX: the same keys, a window beside
-- the editor that follows the file. Typst: its PDF in zathura; Markdown: `mdview`, a viewer with
-- zathura's keys, which draws the file again on every save.
--   \ll  Typst: start / stop `typst watch` (on every change); Markdown: open the viewer
--   \lv  show it (or bring it to the front); Markdown: at the cursor's line
--   \le  the errors (quickfix)
--   \lk  Typst: stop
--   \lx  Markdown: a PDF beside the file (pandoc through Typst, no LaTeX: maths, tables, code)
-- Typst: a main.typ in the folder or above it (within the project) is the document, so a chapter
-- compiles the whole paper; else the file itself. Its PDF lands beside it, as with LaTeX.
-- Zathura has no forward search for it (Typst writes no SyncTeX). `<leader>mp` is the browser
-- preview of Markdown that scrolls along.
local M = {}
local docs = {} -- by document (the main file): { job, viewer, pdf, errors }

local function notify(msg, level)
  vim.notify(msg, level or vim.log.levels.INFO, { title = "docview" })
end

-- where the search for main.typ ends: the project's git root (searched too), else the home folder
local function search_stop(file)
  local git = vim.fs.root(file, { ".git" })
  return git and vim.fs.dirname(git) or vim.env.HOME
end

-- the document a file belongs to, and where its PDF goes
local function target(buf)
  local file = vim.api.nvim_buf_get_name(buf)
  local ft = vim.bo[buf].filetype
  if ft == "typst" then
    local main = vim.fs.find("main.typ", { path = vim.fs.dirname(file), upward = true, stop = search_stop(file) })[1]
    main = main or file
    return { main = main, pdf = (main:gsub("%.typ$", "")) .. ".pdf" }
  end
  return { main = file, pdf = vim.fn.fnamemodify(file, ":r") .. ".pdf" }
end

local function set_errors(d)
  vim.fn.setqflist({}, "r", { title = "docview: " .. vim.fn.fnamemodify(d.main, ":t"), items = d.errors })
end

local function view(d)
  if d.viewer and vim.fn.jobwait({ d.viewer }, 0)[1] == -1 then
    local pid = vim.fn.jobpid(d.viewer)
    vim.system({ "swaymsg", "[pid=" .. pid .. "] focus" })
    return
  end
  if vim.fn.filereadable(d.pdf) == 0 then
    notify("no PDF yet: \\ll compiles it")
    return
  end
  d.viewer = vim.fn.jobstart({ "zathura", d.pdf }, {
    detach = true,
    on_exit = function() d.viewer = nil end,
  })
end

-- Typst: one `typst watch`, its messages parsed as they come
local function start_typst(d)
  d.errors = {}
  local opened = false
  local strip = function(s) return (s:gsub("\27%[[%d;]*%a", ""):gsub("\r", "")) end
  local function line(l)
    l = strip(l)
    if l:find("compiling %.%.%.") then
      d.errors = {}
    elseif l:find("compiled successfully") then
      d.errors = {}
      vim.schedule(function()
        set_errors(d)
        if not opened then
          opened = true
          view(d)
        end
      end)
    else
      local f, ln, col, sev, msg = l:match("^(.-):(%d+):(%d+): (%a+): (.*)$")
      if f then
        table.insert(d.errors, {
          filename = vim.fs.joinpath(vim.fs.dirname(d.main), f),
          lnum = tonumber(ln), col = tonumber(col), text = msg,
          type = sev == "error" and "E" or "W",
        })
        vim.schedule(function() set_errors(d) end)
      end
    end
  end
  d.job = vim.fn.jobstart({ "typst", "watch", "--diagnostic-format", "short", d.main, d.pdf }, {
    cwd = vim.fs.dirname(d.main),
    on_stderr = function(_, data) for _, l in ipairs(data) do line(l) end end,
    on_stdout = function(_, data) for _, l in ipairs(data) do line(l) end end,
    on_exit = function() d.job = nil end,
  })
end

-- Markdown: one window per file, which watches the file itself (also after nvim)
local function view_markdown(buf)
  if vim.fn.executable("mdview-app") == 0 then
    notify("mdview is not installed yet: hub switch", vim.log.levels.ERROR)
    return
  end
  local file = vim.api.nvim_buf_get_name(buf)
  if vim.fn.filereadable(file) == 0 then
    notify("not saved yet: :w first")
    return
  end
  vim.fn.jobstart({ "mdview", file, tostring(vim.fn.line(".")) }, { detach = true })
end

local function markdown_pdf(d)
  vim.system({
    "pandoc", d.main, "-o", d.pdf, "--pdf-engine=typst",
    "-V", "mainfont=Libertinus Serif", "-V", "codefont=JetBrains Mono",
    "-V", "papersize=a4", "-V", "margin.x=2.5cm", "-V", "margin.y=2.5cm",
  }, { cwd = vim.fs.dirname(d.main), text = true }, function(r)
    vim.schedule(function()
      d.errors = r.code ~= 0 and { { filename = d.main, lnum = 1, text = vim.trim(r.stderr or "pandoc failed") } } or {}
      set_errors(d)
      if r.code ~= 0 then
        notify("pandoc: " .. vim.trim(r.stderr or ""), vim.log.levels.ERROR)
      else
        notify("written: " .. vim.fn.fnamemodify(d.pdf, ":~:."))
      end
    end)
  end)
end

local function running(d)
  return d and d.job ~= nil
end

function M.stop(buf)
  local t = target(buf)
  local d = docs[t.main]
  if not running(d) then return false end
  vim.fn.jobstop(d.job)
  d.job = nil
  notify("stopped: " .. vim.fn.fnamemodify(d.main, ":t"))
  return true
end

function M.toggle(buf)
  if M.stop(buf) then return end
  local t = target(buf)
  local d = docs[t.main] or t
  docs[t.main] = d
  start_typst(d)
  notify("compiling " .. vim.fn.fnamemodify(d.main, ":t") .. " → " .. vim.fn.fnamemodify(d.pdf, ":t"))
end

function M.setup()
  local group = vim.api.nvim_create_augroup("docview", { clear = true })
  vim.api.nvim_create_autocmd("FileType", {
    group = group,
    pattern = { "typst", "markdown" },
    callback = function(ev)
      local map = function(lhs, fn, desc)
        vim.keymap.set("n", lhs, fn, { buffer = ev.buf, desc = desc })
      end
      local markdown = vim.bo[ev.buf].filetype == "markdown"
      if markdown then
        map("<localleader>ll", function() view_markdown(ev.buf) end, "Live view")
        map("<localleader>lv", function() view_markdown(ev.buf) end, "Live view at the cursor")
      else
        map("<localleader>ll", function() M.toggle(ev.buf) end, "Compile (start/stop)")
        map("<localleader>lv", function()
          local t = target(ev.buf)
          docs[t.main] = docs[t.main] or t
          view(docs[t.main])
        end, "View PDF")
        map("<localleader>lk", function() M.stop(ev.buf) end, "Stop compiling")
      end
      map("<localleader>le", function()
        local t = target(ev.buf)
        local d = docs[t.main]
        if d and #(d.errors or {}) > 0 then set_errors(d); vim.cmd.copen() else notify("no errors") end
      end, "Errors")
      if markdown then
        map("<localleader>lx", function()
          local t = target(ev.buf)
          docs[t.main] = docs[t.main] or t
          markdown_pdf(docs[t.main])
        end, "PDF beside the file")
      end
    end,
  })
  -- nothing keeps compiling after nvim (zathura stays open)
  vim.api.nvim_create_autocmd("VimLeavePre", {
    group = group,
    callback = function()
      for _, d in pairs(docs) do
        if d.job then vim.fn.jobstop(d.job) end
      end
    end,
  })
end

return M
