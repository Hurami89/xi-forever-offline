--[[
gr_wiki_helper.lua: runs the bundled BG Wiki helper (helper/bgwiki_helper.py on the bundled embeddable Python in
helper/python/) for gr_wiki.lua, without freezing the game. Advisory and display only.

  <addon>/helper/python/python.exe          the official Python embeddable runtime (packaged in the Core tier)
  <addon>/helper/bgwiki_helper.py           our standard-library script; opens the index READ-ONLY
  <Ashita>/config/addons/GambitsRevamped/wiki/bg-wiki.sqlite    the player's copy of the offline index (never downloaded)

How a lookup runs: the addon starts ONE helper process for the term with its output going to a file
(wiki/q/<n>.lua, written by the helper to a temporary name and renamed when complete), then looks for that file once
per frame. Nothing waits on the process. A result is cached per term; a query that has not answered after TIMEOUT
seconds is given up (the panel then falls back to the Lua pack, if there is one).

How the process is started (the least fragile way that shows no console window):
  1. LuaJIT ffi, kernel32 CreateProcessA with CREATE_NO_WINDOW. kernel32 is already loaded in every Windows process:
     no DLL is added, nothing is registered, PATH is not touched. The handles are closed at once.
  2. If ffi is unavailable: os.execute('start "" /b pythonw.exe ...'). This can flash a console for a moment.
The helper's own arguments are built here from fixed paths and a sanitised term (letters, digits, space, : ' - .).
]]

local H = {
    TIMEOUT = 8,
    MAX_RESULT = 256 * 1024,
    MAX_CACHE = 200,
    cache = {},
    failed = {}, -- term key -> { res, untilt }: a failed ask is not repeated for FAIL_HOLD seconds
    FAIL_HOLD = 60,
    pending = {}, -- term key -> { out, started, term }
    seq = 0,
}

local opts = {
    addon = function() return nil end, -- addon folder, ends with /
    root = function() return nil end, -- config folder, ends with /
    clock = os.clock,
    mkdir = function() end,
}

function H.init(o)
    for k, v in pairs(o or {}) do opts[k] = v end
end

local function exists(p)
    if not p then return false end
    local f = io.open(p, 'rb')
    if f then f:close() return true end
    return false
end

local function size_of(p)
    local f = p and io.open(p, 'rb')
    if not f then return nil end
    local n = f:seek('end')
    f:close()
    return n
end

function H.paths()
    local a, r = opts.addon(), opts.root()
    return {
        python = a and (a .. 'helper/python/python.exe') or nil,
        pythonw = a and (a .. 'helper/python/pythonw.exe') or nil,
        script = a and (a .. 'helper/bgwiki_helper.py') or nil,
        index = r and (r .. 'wiki/bg-wiki.sqlite') or nil,
        qdir = r and (r .. 'wiki/q/') or nil,
    }
end

-- 'ready', or the first missing piece: 'no runtime', 'no script', 'no index'
function H.state()
    local p = H.paths()
    if not exists(p.python) then return 'no runtime', p end
    if not exists(p.script) then return 'no script', p end
    if not exists(p.index) then return 'no index', p end
    return 'ready', p
end

function H.usable()
    return (H.state()) == 'ready'
end

local function key(term)
    return (tostring(term or ''):lower():gsub('[^%a%d]', ''))
end

function H.sanitize(term)
    local t = tostring(term or ''):gsub("[^%w %-:'%.]", ' '):gsub('%s+', ' '):gsub('^ ', ''):gsub(' $', '')
    return t:sub(1, 80)
end

local function q(s) return '"' .. tostring(s):gsub('/', '\\') .. '"' end

-- the default way to start the helper (see the header); returns true when a process was started
local ffi_ready
local function spawn_ffi(cmdline, cwd)
    local okf, ffi = pcall(require, 'ffi')
    if not okf or ffi.os ~= 'Windows' then return false end
    if not ffi_ready then
        local okc = pcall(ffi.cdef, [[
            typedef struct { unsigned long cb; char *lpReserved; char *lpDesktop; char *lpTitle; unsigned long dwX, dwY,
                dwXSize, dwYSize, dwXCountChars, dwYCountChars, dwFillAttribute, dwFlags; unsigned short wShowWindow,
                cbReserved2; unsigned char *lpReserved2; void *hStdInput, *hStdOutput, *hStdError; } GR_STARTUPINFOA;
            typedef struct { void *hProcess; void *hThread; unsigned long dwProcessId, dwThreadId; } GR_PROCESS_INFORMATION;
            int CreateProcessA(const char *app, char *cmd, void *pa, void *ta, int inherit, unsigned long flags,
                void *env, const char *cwd, GR_STARTUPINFOA *si, GR_PROCESS_INFORMATION *pi);
            int CloseHandle(void *h);
        ]])
        ffi_ready = okc or 'failed'
    end
    if ffi_ready == 'failed' then return false end
    local si = ffi.new('GR_STARTUPINFOA')
    si.cb = ffi.sizeof(si)
    si.dwFlags = 1 -- STARTF_USESHOWWINDOW
    si.wShowWindow = 0 -- SW_HIDE
    local pi = ffi.new('GR_PROCESS_INFORMATION')
    local buf = ffi.new('char[?]', #cmdline + 1, cmdline)
    local CREATE_NO_WINDOW, DETACHED = 0x08000000, 0x00000200 -- and CREATE_NEW_PROCESS_GROUP
    local ok = ffi.C.CreateProcessA(nil, buf, nil, nil, 0, CREATE_NO_WINDOW + DETACHED, nil, cwd, si, pi)
    if ok == 0 then return false end
    ffi.C.CloseHandle(pi.hThread)
    ffi.C.CloseHandle(pi.hProcess)
    return true
end

function H.spawn(args, p)
    local cmdline = q(p.python) .. ' ' .. args
    local cwd = (p.qdir or ''):gsub('/', '\\')
    if spawn_ffi(cmdline, cwd ~= '' and cwd or nil) then return true end
    if type(os.execute) == 'function' then
        local exe = exists(p.pythonw) and p.pythonw or p.python
        os.execute('start "" /b ' .. q(exe) .. ' ' .. args)
        return true
    end
    return false
end

-- ask for a term: returns a cached result table, or nil while the helper works (H.poll delivers it later)
function H.ask(term)
    local k = key(term)
    if #k < 1 then return { status = 'absent', term = term } end
    if H.cache[k] then return H.cache[k] end
    local fl = H.failed[k]
    if fl then
        if opts.clock() < fl.untilt then return fl.res end
        H.failed[k] = nil
    end
    if H.pending[k] then return nil end
    local st, p = H.state()
    if st ~= 'ready' then return { status = 'helper_missing', why = st } end
    pcall(opts.mkdir, p.qdir)
    H.seq = H.seq + 1
    local out = p.qdir .. string.format('q%d_%d.lua', os.time() % 100000, H.seq)
    os.remove(out)
    local args = '-I -B ' .. q(p.script) .. ' --index ' .. q(p.index) .. ' --out ' .. q(out) .. ' --format lua query ' .. q(H.sanitize(term)) .. ' --max 3'
    local ok = pcall(H.spawn, args, p)
    if not ok then return { status = 'helper_failed', why = 'could not start the helper' } end
    H.pending[k] = { out = out, started = opts.clock(), term = term }
    return nil
end

local function read_result(path)
    local n = size_of(path)
    if not n or n > H.MAX_RESULT then return nil end
    local chunk = loadfile(path)
    if not chunk then return nil end
    if setfenv then setfenv(chunk, {}) end
    local ok, t = pcall(chunk)
    if not ok or type(t) ~= 'table' or t.format ~= 1 then return nil end
    return t
end

local function remember(k, res)
    local n = 0
    for _ in pairs(H.cache) do n = n + 1 end
    if n >= H.MAX_CACHE then H.cache = {} end
    H.cache[k] = res
end

-- once per frame: pick up finished answers; returns a list of { term, result } that arrived (or timed out)
function H.poll()
    local done = {}
    for k, job in pairs(H.pending) do
        local res
        if exists(job.out) then
            res = read_result(job.out) or { status = 'helper_failed', why = 'unreadable helper answer' }
            os.remove(job.out)
        elseif opts.clock() - job.started > H.TIMEOUT then
            res = { status = 'helper_failed', why = 'the helper did not answer in ' .. H.TIMEOUT .. ' s' }
        end
        if res then
            H.pending[k] = nil
            if res.status == 'found' or res.status == 'absent' then remember(k, res)
            else H.failed[k] = { res = res, untilt = opts.clock() + H.FAIL_HOLD } end
            done[#done + 1] = { term = job.term, key = k, result = res }
        end
    end
    return done
end

function H.busy()
    return next(H.pending) ~= nil
end

-- the lines /gambit wiki setup prints
function H.report(pack_path, source_dir, find_source)
    local st, p = H.state()
    local out = {}
    local function line(ok, what, path, extra)
        out[#out + 1] = string.format('%s %s: %s%s', ok and '[ok]' or '[--]', what, tostring(path or '?'), extra or '')
    end
    line(exists(p.python), 'Python runtime (bundled)', p.python)
    line(exists(p.script), 'helper script', p.script)
    local n = size_of(p.index)
    line(n ~= nil, 'wiki index', p.index, n and string.format(' (%d bytes)', n) or ' (copy bg-wiki-2026.11.01.sqlite here, renamed bg-wiki.sqlite)')
    line(exists(pack_path), 'Lua pack (fallback)', pack_path)
    if source_dir and find_source then
        local a = find_source(source_dir, 'bg-wiki')
        local r = find_source(source_dir, 'bg-wiki-redirects')
        line(a ~= nil and r ~= nil, 'pack source files (for /gambit wiki build)', source_dir)
    end
    if st == 'ready' then
        out[#out + 1] = 'Helper ready: /gambit wiki <term> uses it.'
    elseif exists(pack_path) then
        out[#out + 1] = 'Helper not ready (' .. st .. '): lookups use the Lua pack.'
    else
        out[#out + 1] = 'Helper not ready (' .. st .. ') and no Lua pack: see docs/BGWIKI_LOOKUP.md.'
    end
    return out
end

H.exists = exists
return H
