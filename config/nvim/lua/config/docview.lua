-- Typst and Markdown as you edit them, the way vimtex does LaTeX: the same keys, the PDF in
-- zathura, which redraws it whenever it changes.
--   \ll  start / stop compiling (Typst: `typst watch`, on every change; Markdown: pandoc on save)
--   \lv  show the PDF in zathura (or bring it to the front)
--   \le  the errors (quickfix)
--   \lk  stop
--   \lx  Markdown: the PDF beside the file (the preview itself lives in ~/.cache/docview, so notes
--        folders, which learn reads, do not fill with PDFs)
-- Typst: a main.typ in the folder or above it (within the project) is the document, so a chapter
-- compiles the whole paper; else the file itself. Its PDF lands beside it, as with LaTeX.
-- Markdown goes through pandoc to Typst (no LaTeX, a third of a second): maths, tables, code.
-- Zathura has no forward search for these (Typst writes no SyncTeX); `<leader>mp` is the browser
-- preview of Markdown that scrolls along.
local M = {}
local docs = {} -- by document (the main file): { job, viewer, pdf, errors, kind }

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
    return { kind = "typst", main = main, pdf = (main:gsub("%.typ$", "")) .. ".pdf" }
  end
  local cache = vim.fn.stdpath("cache") .. "/docview"
  vim.fn.mkdir(cache, "p")
  local name = vim.fn.fnamemodify(file, ":t:r") .. "-" .. vim.fn.sha256(file):sub(1, 8) .. ".pdf"
  return { kind = "markdown", main = file, pdf = cache .. "/" .. name }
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

-- Markdown: pandoc on start and on every save
local function compile_markdown(d, out, quiet)
  out = out or d.pdf
  vim.system({
    "pandoc", d.main, "-o", out, "--pdf-engine=typst",
    "-V", "mainfont=Libertinus Serif", "-V", "codefont=JetBrains Mono",
    "-V", "papersize=a4", "-V", "margin.x=2.5cm", "-V", "margin.y=2.5cm",
  }, { cwd = vim.fs.dirname(d.main), text = true }, function(r)
    vim.schedule(function()
      if r.code ~= 0 then
        d.errors = { { filename = d.main, lnum = 1, text = vim.trim(r.stderr or "pandoc failed") } }
        set_errors(d)
        notify("pandoc: " .. vim.trim(r.stderr or ""), vim.log.levels.ERROR)
        return
      end
      d.errors = {}
      set_errors(d)
      if out ~= d.pdf then
        notify("written: " .. vim.fn.fnamemodify(out, ":~:."))
      elseif not quiet and not d.viewer then
        view(d)
      end
    end)
  end)
end

local function start_markdown(d, buf)
  d.job = vim.api.nvim_create_autocmd("BufWritePost", {
    buffer = buf,
    callback = function() compile_markdown(d, nil, true) end,
  })
  compile_markdown(d)
end

local function running(d)
  return d and d.job ~= nil
end

function M.stop(buf)
  local t = target(buf)
  local d = docs[t.main]
  if not running(d) then return false end
  if d.kind == "typst" then vim.fn.jobstop(d.job) else vim.api.nvim_del_autocmd(d.job) end
  d.job = nil
  notify("stopped: " .. vim.fn.fnamemodify(d.main, ":t"))
  return true
end

function M.toggle(buf)
  if M.stop(buf) then return end
  local t = target(buf)
  local d = docs[t.main] or t
  docs[t.main] = d
  if d.kind == "typst" then start_typst(d) else start_markdown(d, buf) end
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
      map("<localleader>ll", function() M.toggle(ev.buf) end, "Compile (start/stop)")
      map("<localleader>lv", function()
        local t = target(ev.buf)
        docs[t.main] = docs[t.main] or t
        view(docs[t.main])
      end, "View PDF")
      map("<localleader>le", function()
        local t = target(ev.buf)
        local d = docs[t.main]
        if d and #(d.errors or {}) > 0 then set_errors(d); vim.cmd.copen() else notify("no errors") end
      end, "Errors")
      map("<localleader>lk", function() M.stop(ev.buf) end, "Stop compiling")
      if vim.bo[ev.buf].filetype == "markdown" then
        map("<localleader>lx", function()
          local t = target(ev.buf)
          compile_markdown(docs[t.main] or t, (t.main:gsub("%.md$", "")) .. ".pdf")
        end, "PDF beside the file")
      end
    end,
  })
  -- nothing keeps compiling after nvim (zathura stays open)
  vim.api.nvim_create_autocmd("VimLeavePre", {
    group = group,
    callback = function()
      for _, d in pairs(docs) do
        if d.kind == "typst" and d.job then vim.fn.jobstop(d.job) end
      end
    end,
  })
end

return M
