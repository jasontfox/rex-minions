local activity = require("activity")
local panel = require("panel")
local VERSION = "v0.8.0-dev"

local style = rex.tui.style
local styles = {
    bold = style { bold = true },
    muted = style { fg = "#93a7bf" },
    subtitle = style { fg = "#889db9" },
    recent = style { fg = "#69e1c7" },
    mint = style { fg = "#69e1c7", bold = true },
    amber = style { fg = "#ffd487", bold = true },
}

local function absolute(path)
    return type(path) == "string" and path:sub(1, 1) == "/"
end

local function directory(lookup)
    local ok, path = pcall(lookup)
    if ok and absolute(path) then
        return (path:gsub("/+$", ""))
    end
end

local function file_metadata(path)
    if absolute(path) then
        local ok, metadata = pcall(rex.fs.stat, path)
        if ok and type(metadata) == "table" and metadata.kind == "file" then
            return metadata
        end
    end
end

local function readable(path)
    local ok, closed = pcall(function()
        local file = io.open(path, "rb")
        return file and file:close()
    end)
    return ok and closed
end

local function resolve_installation()
    local python = os.getenv("MINIONS_PYTHON") or "/usr/bin/python3"
    local metadata = file_metadata(python)
    if not metadata or metadata.executable ~= true then
        return nil, "Check Minions Python"
    end
    local watcher = os.getenv("MINIONS_WATCHER")
    if watcher == nil then
        -- Rex resolves this relative to the calling Lua function.
        local script = directory(function() return rex.fs.script_dir() end)
        watcher = script and script .. "/watch.py"
    end
    if not file_metadata(watcher) or not readable(watcher) then
        return nil, "Check Minions watch.py"
    end
    return python, watcher
end

local function resolve_source(options)
    local path = options.path
    local home = directory(rex.fs.home_dir)
    local managed_directory = home and home .. "/.rex-minions"
    local default = managed_directory and managed_directory .. "/activity.json"
    if path == nil then
        if default == nil then
            return nil, nil, "Check server HOME"
        end
        path = default
    end
    if not absolute(path) then
        return nil
    end
    if path == default and not options.external then
        return path, managed_directory
    end
    return path
end

local demand = {}
local pending, owned, hint, suspended
local backoff = 1
local start_delay = 0.05
local starting_hint, retry_hint = "Starting Minions", "Retrying Minions"

local function schedule(delay, callback)
    local timer = {}
    pending = timer
    timer.handle = rex.after(delay, function()
        if pending ~= timer then
            return
        end
        pending = nil
        if next(demand) then
            callback()
        end
    end)
end

local start
local function retry(message)
    hint = message or retry_hint
    schedule(backoff, start)
    backoff = math.min(backoff * 2, 30)
end

local function mtime(path)
    local metadata = file_metadata(path)
    if metadata and type(metadata.mtime) == "number" then
        return metadata.mtime
    end
end

local function monitor_contention(path)
    local previous = mtime(path)
    local last_progress = rex.time.now()
    local function sample_mtime()
        local current = mtime(path)
        local now = rex.time.now()
        if previous and current and current > previous then
            last_progress = now
            hint, backoff = nil, 1
        end
        previous = current
        if now - last_progress >= 6 then
            retry()
        else
            schedule(2, sample_mtime)
        end
    end
    hint = retry_hint
    schedule(2, sample_mtime)
end

local function kill(run)
    if run.handle then
        local ok, _, err = pcall(function() return run.handle:kill() end)
        run.signal_failed = not ok or err ~= nil
    end
end

local function wait(run)
    -- API 65 only permits a protected wait once it can return without yielding.
    while true do
        local ok, running = pcall(function() return run.handle:running() end)
        if not ok or not running then
            break
        end
        if run.signal_failed then
            kill(run)
        end
        rex.sleep(0.25)
    end
    return pcall(function() return run.handle:wait() end)
end

local function finish(run, result, wait_failed)
    owned = nil
    if not next(demand) then
        return
    end
    if run.stopping then
        hint = starting_hint
        schedule(start_delay, start)
        return
    end
    if rex.time.now() - run.started >= 10 then
        backoff = 1
    end
    if wait_failed then
        retry()
    elseif type(result) ~= "table" or type(result.code) ~= "number" then
        hint, suspended = "Update Rex for Minions", true
    elseif result.code == 75 then
        monitor_contention(run.directory .. "/activity.json")
    else
        retry()
    end
end

start = function()
    local _, managed_directory = next(demand)
    local run = { directory = managed_directory }
    owned = run
    local python, watcher = resolve_installation()
    if run.stopping then
        finish(run)
        return
    end
    if not python then
        owned = nil
        retry(watcher)
        return
    end

    local ok, handle = pcall(function()
        return rex.exec.start({ python, "-B", watcher, "--directory", managed_directory },
            { stdout = false, stderr = false })
    end)
    if not ok or not handle then
        if run.stopping then
            finish(run)
        else
            owned = nil
            retry()
        end
        return
    end
    run.handle, run.started = handle, rex.time.now()
    if run.stopping then
        kill(run)
    else
        hint = nil
    end

    local waited, result = wait(run)
    local wait_failed = not waited
    if wait_failed then
        -- Keep the Rex callback that owns the child alive until it is reaped.
        hint = next(demand) and retry_hint or nil
        while not waited do
            kill(run)
            waited, result = wait(run)
            if not waited then
                rex.sleep(1)
            end
        end
    end
    finish(run, result, wait_failed)
end

local function set_demand(previous, lifetime, managed_directory)
    if previous then
        demand[previous] = nil
    end
    if managed_directory then
        demand[lifetime] = managed_directory
    end
    if next(demand) then
        if not pending and not owned and not suspended then
            hint = starting_hint
            schedule(start_delay, start)
        end
    elseif previous then
        local timer = pending
        pending, hint, suspended, backoff = nil, nil, nil, 1
        if timer and timer.handle then
            pcall(function() timer.handle:cancel() end)
        end
        if owned and not owned.stopping then
            owned.stopping = true
            kill(owned)
        end
    end
end

local function supervisor_hint(now)
    if owned and not owned.stopping and owned.started and not hint then
        if now - owned.started < 2 then
            return starting_hint
        end
    end
    return hint
end

local function layout(self)
    local cache = self.cache
    local now = rex.time.now()
    local warning
    if cache.view.status == "error" and not cache.trusted then
        warning = cache.managed and supervisor_hint(now) or cache.hint
    end
    if cache.picker then
        local result = panel.picker(cache.view, cache.picker, cache.width, cache.height,
            self.options.ascii == true, math.floor(now), warning)
        cache.picker.first = result.first
        cache.moving = false
        return result
    end
    local result = panel.layout(cache.view, cache.width, cache.height, cache.first,
        self.state.motion, self.options.ascii == true, math.floor(now * 4) % 4, math.floor(now), warning)
    if cache.version_until and now < cache.version_until and #result.lines > 0 then
        local text = "Minions " .. VERSION
        result.lines[#result.lines] = { { text = text:sub(1, cache.width), style = "mint" } }
    end
    cache.first = result.first
    cache.moving = result.moving
    return result
end

local function animate(self)
    local cache = self.cache
    if cache.pending or not cache.moving then
        return
    end

    cache.pending = true
    local lifetime = cache.lifetime
    self:after(0.25, function(block)
        local current = block.cache
        if current.lifetime ~= lifetime then
            return
        end
        current.pending = false
        if current.moving then
            block:redraw()
            animate(block)
        end
    end)
end

local function refresh(self)
    if self.cache.width then
        layout(self)
    end
    self:redraw()
    animate(self)
end

local function selected(choice, kind, id)
    return choice.kind == kind and choice.id == id
end

local function apply_scope(self)
    local cache, state = self.cache, self.state
    local choice
    for _, candidate in ipairs(cache.choices) do
        if selected(candidate, state.scope_kind, state.scope_id) then
            choice = candidate
            break
        end
    end
    cache.view = activity.scope(cache.unfiltered, choice, state.scope_kind, state.scope_id)
end

local function update_picker(cache, reset)
    local picker = cache.picker
    local prior = picker.index and picker.matches[picker.index]
    local matches, index = {}, nil
    for _, choice in ipairs(cache.choices) do
        if choice.name:lower():find(picker.query, 1, true)
            or panel.task_label(choice.name):lower():find(picker.query, 1, true)
            or (choice.id and choice.id:lower():find(picker.query, 1, true)) then
            matches[#matches + 1] = choice
            if prior and selected(choice, prior.kind, prior.id) then
                index = #matches
            end
        end
    end
    picker.matches = matches
    picker.index = reset and #matches > 0 and 1 or index
    picker.recent_available = cache.unfiltered.sessions ~= nil
    if reset then
        picker.first = 1
    end
end

local function sample(self)
    local cache, state = self.cache, self.state
    local rows = cache.view.rows
    local anchor = cache.first > 1 and rows[cache.first]
    local view
    if cache.path then
        view = activity.read(cache.path, cache.trusted, os.time())
    else
        view = { status = "error", sample = 0, rows = {}, recent = 0, quiet = 0 }
    end
    if view.status == "ok" then
        cache.trusted = view
        if view.feed then
            if state.scope_feed and state.scope_feed ~= view.feed then
                state.scope_kind, state.scope_id = "all", nil
                cache.picker, cache.first, anchor = nil, 1, nil
            end
            state.scope_feed = view.feed
        end
    end
    cache.unfiltered = view
    cache.choices = activity.choices(view)
    apply_scope(self)
    if cache.picker then
        update_picker(cache, false)
    end
    if anchor then
        for index, row in ipairs(cache.view.rows) do
            if row.thread == anchor.thread then
                cache.first = index
                break
            end
        end
    end
    refresh(self)
end

local function poll(self)
    sample(self)
    local lifetime = self.cache.lifetime
    self:after(1, function(block)
        if block.cache.lifetime == lifetime then
            poll(block)
        end
    end)
end

local function scroll(self, delta)
    local cache = self.cache
    local picker = cache.picker
    if picker then
        if #picker.matches > 0 then
            local index = picker.index and picker.index + delta or picker.first
            picker.index = math.max(1, math.min(#picker.matches, index))
        end
        refresh(self)
        return
    end
    cache.first = math.max(1, math.min(#cache.view.rows, cache.first + delta))
    refresh(self)
end

local function set_scope(self, kind, id)
    self.cache.version_until = nil
    self.state.scope_kind, self.state.scope_id = kind, id
    self.cache.picker, self.cache.first = nil, 1
    apply_scope(self)
    refresh(self)
end

local function open_picker(self)
    local cache = self.cache
    cache.version_until = nil
    cache.picker = { query = "", matches = {}, first = 1 }
    update_picker(cache, false)
    for index, choice in ipairs(cache.picker.matches) do
        if selected(choice, self.state.scope_kind, self.state.scope_id) then
            cache.picker.index = index
            break
        end
    end
    refresh(self)
end

local function edit_query(self, query)
    local picker = self.cache.picker
    if query ~= picker.query then
        picker.query = query
        update_picker(self.cache, true)
        refresh(self)
    end
end

local function text_key(self, key)
    local picker = self.cache.picker
    if picker then
        if #picker.query < 128 then
            edit_query(self, picker.query .. key)
        end
    elseif key == "s" then
        open_picker(self)
    elseif key == "a" then
        set_scope(self, "all")
    elseif key == "v" then
        self.cache.version_until = rex.time.now() + 4
        refresh(self)
    elseif key == "m" then
        self.state.motion = not self.state.motion
        refresh(self)
    end
end

local keys = {
    up = function(self) scroll(self, -1) end,
    down = function(self) scroll(self, 1) end,
    enter = function(self)
        local picker = self.cache.picker
        local choice = picker and picker.index and picker.matches[picker.index]
        if choice then
            set_scope(self, choice.kind, choice.id)
        end
    end,
    escape = function(self)
        if self.cache.picker then
            self.cache.picker = nil
            refresh(self)
        end
    end,
    backspace = function(self)
        local picker = self.cache.picker
        if picker then
            edit_query(self, picker.query:sub(1, -2))
        end
    end,
}
for character in ("abcdefghijklmnopqrstuvwxyz0123456789"):gmatch(".") do
    local key = character
    keys[key] = function(self) text_key(self, key) end
    if key:match("%a") then
        keys["shift+" .. key] = function(self)
            if self.cache.picker then
                text_key(self, key)
            end
        end
    end
end
keys["-"] = function(self) text_key(self, "-") end
keys["shift+-"] = function(self) text_key(self, "_") end
keys.space = function(self) text_key(self, " ") end

rex.block_type {
    name = "local.minions.activity",
    title = "Minions",
    description = "Recorded Codex activity across local sessions.",
    options = { path = "string?", external = "boolean?", motion = "boolean?", ascii = "boolean?" },
    methods = {
        set_session = {
            description = "Filter this Minions block by full Codex session ID.",
            args = { session_id = "string" },
            run = function(self, args)
                if not activity.valid_session_id(args.session_id) then
                    error("Invalid Codex session_id")
                end
                -- A skill can select a session before the first watcher sample.
                set_scope(self, "session", args.session_id)
                return { session_id = args.session_id, matched = self.cache.view.scope ~= nil }
            end,
        },
    },
    create = function(self)
        if self.state.motion == nil then
            self.state.motion = self.options.motion ~= false
        end
        local state, cache = self.state, self.cache
        local managed_directory
        cache.path, managed_directory, cache.hint = resolve_source(self.options)
        if not cache.path or state.scope_path ~= cache.path then
            state.scope_path, state.scope_feed = cache.path, nil
            state.scope_kind, state.scope_id = "all", nil
        end

        local previous = cache.managed and cache.lifetime
        cache.lifetime = {}
        cache.managed = managed_directory ~= nil
        if previous or cache.managed then
            set_demand(previous, cache.lifetime, managed_directory)
        end
        cache.view = { status = "error", sample = 0, rows = {}, recent = 0, quiet = 0 }
        cache.trusted = nil
        cache.version_until = nil
        cache.picker = nil
        cache.width, cache.height = nil, nil
        cache.first, cache.moving, cache.pending = 1, false, false
        poll(self)
    end,
    close = function(self)
        local cache = self.cache
        if cache.managed and cache.lifetime then
            set_demand(cache.lifetime)
        end
        cache.lifetime = nil
    end,
    draw = function(self, frame)
        local cache = self.cache
        cache.width, cache.height = frame.width, frame.height
        for y, line in ipairs(layout(self).lines) do
            local spans = {}
            for i, span in ipairs(line) do
                local span_style = styles[span.style]
                spans[i] = span_style and span_style(span.text) or span.text
            end
            if #spans > 0 then
                frame:print(1, y, table.unpack(spans))
            end
        end
    end,
    keys = keys,
}
