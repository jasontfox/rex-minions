local activity = require("activity")
local panel = require("panel")

local style = rex.tui.style
local styles = {
    bold = style { bold = true },
    muted = style { fg = "#93a7bf" },
    mint = style { fg = "#69e1c7", bold = true },
    amber = style { fg = "#ffd487", bold = true },
}

local function layout(self)
    local cache = self.cache
    local now = rex.time.now()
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

local function sample(self)
    local cache = self.cache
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
    end
    if anchor then
        for index, row in ipairs(view.rows) do
            if row.thread == anchor.thread then
                cache.first = index
                break
            end
        end
    end
    cache.view = view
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
    cache.first = math.max(1, math.min(#cache.view.rows, cache.first + delta))
    refresh(self)
end

rex.block_type {
    name = "local.minions.activity",
    title = "Minions",
    description = "Recorded Codex activity across local sessions.",
    options = { path = "string", motion = "boolean?", ascii = "boolean?" },
    create = function(self)
        if self.state.motion == nil then
            self.state.motion = self.options.motion ~= false
        end

        local cache = self.cache
        cache.lifetime = {}
        cache.view = { status = "error", sample = 0, rows = {}, recent = 0, quiet = 0 }
        cache.trusted = nil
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
    keys = {
        up = function(self) scroll(self, -1) end,
        down = function(self) scroll(self, 1) end,
        m = function(self)
            self.state.motion = not self.state.motion
            refresh(self)
        end,
    },
}
