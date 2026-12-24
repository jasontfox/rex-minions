local activity = require("activity")
local panel = require("panel")

local style = rex.tui.style
local styles = {
    bold = style { bold = true },
    muted = style { fg = "#93a7bf" },
    subtitle = style { fg = "#889db9" },
    recent = style { fg = "#69e1c7" },
    mint = style { fg = "#69e1c7", bold = true },
    amber = style { fg = "#ffd487", bold = true },
}

local function layout(self)
    local cache = self.cache
    local now = rex.time.now()
    if cache.picker then
        local result = panel.picker(cache.view, cache.picker, cache.width, cache.height,
            self.options.ascii == true, math.floor(now))
        cache.picker.first = result.first
        cache.moving = false
        return result
    end
    local result = panel.layout(cache.view, cache.width, cache.height, cache.first,
        self.state.motion, self.options.ascii == true, math.floor(now * 4) % 4, math.floor(now))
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
    if self.options.path:sub(1, 1) == "/" then
        view = activity.read(self.options.path, cache.trusted, os.time())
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
    self.state.scope_kind, self.state.scope_id = kind, id
    self.cache.picker, self.cache.first = nil, 1
    apply_scope(self)
    refresh(self)
end

local function open_picker(self)
    local cache = self.cache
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
    options = { path = "string", motion = "boolean?", ascii = "boolean?" },
    create = function(self)
        if self.state.motion == nil then
            self.state.motion = self.options.motion ~= false
        end
        local state = self.state
        if state.scope_path ~= self.options.path then
            state.scope_path, state.scope_feed = self.options.path, nil
            state.scope_kind, state.scope_id = "all", nil
        end

        local cache = self.cache
        cache.lifetime = {}
        cache.view = { status = "error", sample = 0, rows = {}, recent = 0, quiet = 0 }
        cache.trusted = nil
        cache.picker = nil
        cache.width, cache.height = nil, nil
        cache.first, cache.moving, cache.pending = 1, false, false
        poll(self)
    end,
    close = function(self)
        self.cache.lifetime = nil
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
