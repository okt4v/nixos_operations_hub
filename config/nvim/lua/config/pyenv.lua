-- Python environment of a project, for pyright and neotest.
--
-- A uv project keeps its packages in <project>/.venv. nvim started outside
-- direnv (a launcher, `pj`, a project without .envrc) has no VIRTUAL_ENV, so
-- pyright would read the system Python and call every package missing.
-- Here the venv is found from the file itself; a uv project without one gets
-- `uv sync`, and a change to uv.lock (`uv add`, `uv remove`) restarts pyright
-- so new packages resolve and complete without reopening nvim.
local M = {}

local function python_in(venv)
  local py = venv .. "/bin/python"
  if vim.uv.fs_stat(py) then
    return py
  end
end

-- The venv for a file or directory: .venv/venv upward (not past $HOME), else $VIRTUAL_ENV
function M.venv(path)
  path = path and path ~= "" and path or vim.fn.getcwd()
  local found = vim.fs.find({ ".venv", "venv" }, {
    upward = true,
    path = vim.fn.isdirectory(path) == 1 and path or vim.fs.dirname(path),
    stop = vim.env.HOME,
    type = "directory",
  })
  for _, dir in ipairs(found) do
    if python_in(dir) then
      return dir
    end
  end
  local active = vim.env.VIRTUAL_ENV
  if active and python_in(active) then
    return active
  end
end

-- The interpreter to analyse or run a project with
function M.python(path)
  local venv = M.venv(path)
  if venv then
    return python_in(venv)
  end
  local sys = vim.fn.exepath("python3")
  return sys ~= "" and sys or "python3"
end

local function is_uv(root)
  return root and vim.uv.fs_stat(root .. "/uv.lock") ~= nil
end

local syncing = {}

-- `uv sync` in root, then fn()
local function uv_sync(root, fn)
  if syncing[root] or vim.fn.executable("uv") == 0 then
    return
  end
  syncing[root] = true
  vim.notify("uv sync: " .. vim.fn.fnamemodify(root, ":~"), vim.log.levels.INFO)
  vim.system({ "uv", "sync" }, { cwd = root, text = true }, function(res)
    vim.schedule(function()
      syncing[root] = nil
      if res.code ~= 0 then
        vim.notify("uv sync failed:\n" .. (res.stderr or ""), vim.log.levels.ERROR)
        return
      end
      fn()
    end)
  end)
end

local function restart_pyright()
  if #vim.lsp.get_clients({ name = "pyright" }) > 0 then
    vim.cmd("lsp restart pyright")
  end
end

local watched = {}

-- Restart pyright when uv.lock or .venv in root changes (uv writes by rename,
-- so the directory is watched, not the file)
local function watch(root)
  if watched[root] then
    return
  end
  local handle = vim.uv.new_fs_event()
  if not handle then
    return
  end
  watched[root] = handle
  local timer = vim.uv.new_timer()
  handle:start(root, {}, function(err, name)
    if err or (name ~= "uv.lock" and name ~= ".venv") then
      return
    end
    -- uv touches both several times per run: act once it is quiet
    timer:stop()
    timer:start(1500, 0, vim.schedule_wrap(restart_pyright))
  end)
end

-- pyright's before_init: point it at the project's interpreter
function M.before_init(_, config)
  local root = config.root_dir
  if not root then
    return
  end
  config.settings = config.settings or {}
  config.settings.python = config.settings.python or {}
  config.settings.python.pythonPath = M.python(root)
  if is_uv(root) then
    watch(root)
    if not M.venv(root) then
      -- the watcher restarts pyright once .venv appears
      uv_sync(root, function() end)
    end
  end
end

-- :UvSync — install the project's packages and re-read them
vim.api.nvim_create_user_command("UvSync", function()
  local root = vim.fs.root(0, { "uv.lock", "pyproject.toml" })
  if not root then
    vim.notify("no uv project here", vim.log.levels.WARN)
    return
  end
  uv_sync(root, function()
    vim.notify("uv sync: done", vim.log.levels.INFO)
    restart_pyright()
  end)
end, { desc = "uv sync this project and restart pyright" })

return M
