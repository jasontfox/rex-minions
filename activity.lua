local activity = {}

local items = {
    ["Turn start"] = true,
    Command = true,
    Message = true,
    ["File change"] = true,
    Tool = true,
    Other = true,
}

local function uint(value)
    return type(value) == "number" and value >= 0
        and value <= 9007199254740991 and value % 1 == 0
end

local function label(value, limit)
    return type(value) == "string" and #value <= limit
        and value:match("^[A-Za-z0-9_-]+$") ~= nil
end

function activity.valid_session_id(value)
    return label(value, 128)
end

local function valid(snapshot)
    if type(snapshot) ~= "table" or snapshot.version ~= 1
        or not uint(snapshot.sample) or not uint(snapshot.count)
        or type(snapshot.rows) ~= "table" then
        return false
    end
    if snapshot.health == "error" then
        return snapshot.count == 0 and next(snapshot.rows) == nil
    end
    if snapshot.health ~= "ok" then
        return false
    end

    local threads = {}
    local count = 0
    for index, row in pairs(snapshot.rows) do
        if not uint(index) or index < 1 or index > snapshot.count
            or type(row) ~= "table" or not label(row.thread, 128)
            or not label(row.turn, 128)
            or type(row.certain) ~= "boolean"
            or not (activity.valid_session_id(row.session) or (row.session == "" and not row.certain))
            or not label(row.name, 16) or type(row.item) ~= "string" or not items[row.item]
            or not uint(row.at) or threads[row.thread] then
            return false
        end
        threads[row.thread] = true
        count = count + 1
    end
    return count == snapshot.count
end

local function aliases(ids, pad)
    local result, used = {}, {}
    local ordered = {}
    for id in pairs(ids) do
        ordered[#ordered + 1] = id
    end
    table.sort(ordered)
    for _, id in ipairs(ordered) do
        local prefix = id:sub(1, 4)
        if pad then
            prefix = prefix .. ("_"):rep(4 - #prefix)
        end
        if not used[prefix] then
            result[id] = prefix
            used[prefix] = true
        end
    end
    if pad then
        for _, id in ipairs(ordered) do
            local suffix = id:sub(-4)
            if not result[id] and #suffix == 4 and not used[suffix] then
                result[id] = suffix
                used[suffix] = true
            end
        end
    end
    local next_alias = 0
    for _, id in ipairs(ordered) do
        if not result[id] then
            local alias
            repeat
                alias = ("%04x"):format(next_alias)
                next_alias = next_alias + 1
            until not used[alias]
            result[id] = alias
            used[alias] = true
        end
    end
    return result
end

local outcomes = { open = true, completed = true, interrupted = true, failed = true, seen = true }

local function session_metadata(entries)
    if type(entries) ~= "table" then
        return nil
    end
    local ids, count = {}, 0
    for index, entry in pairs(entries) do
        if not uint(index) or index < 1 or index > #entries
            or type(entry) ~= "table" or not activity.valid_session_id(entry.id)
            or not label(entry.name, 16) or not uint(entry.at)
            or not outcomes[entry.outcome] or ids[entry.id] then
            return nil
        end
        ids[entry.id] = true
        count = count + 1
    end
    if count == #entries then
        return entries
    end
end

local function phase(id)
    local value = 0
    for i = 1, #id do
        value = (31 * value + id:byte(i)) % 4
    end
    return value
end

local function load_snapshot(path)
    local ok, raw = pcall(rex.fs.read, path)
    if not ok or type(raw) ~= "string" or #raw > 1024 * 1024 then
        return nil
    end
    local decoded, snapshot = pcall(rex.json.decode, raw)
    if decoded and valid(snapshot) then
        local feed = snapshot.feed
        snapshot.feed = type(feed) == "string" and #feed == 64
            and feed:match("^[0-9a-f]+$") or nil
        snapshot.sessions = session_metadata(snapshot.sessions)
        return snapshot
    end
end

function activity.read(path, previous, now)
    local snapshot = load_snapshot(path)
    local status = "error"
    if snapshot and snapshot.health == "ok" and snapshot.sample <= now then
        status = "ok"
        if now - snapshot.sample > 5 then
            status = "stale"
        end
    end

    local source = status == "ok" and snapshot or previous
    local sample = source and source.sample or 0
    local view = {
        status = status, sample = sample, recent = 0, quiet = 0, rows = {},
        feed = source and source.feed, sessions = source and source.sessions,
    }
    if not source then
        return view
    end

    local ids = {}
    for _, row in ipairs(source.rows) do
        ids[row.thread] = true
        if row.session ~= "" then
            ids[row.session] = true
        end
    end
    local names = aliases(ids)
    for _, row in ipairs(source.rows) do
        local age
        if row.at > 0 and row.at <= sample and row.at <= now then
            age = now - row.at
        end
        local active = status == "ok" and age ~= nil and age <= 60
        view.rows[#view.rows + 1] = {
            thread = row.thread, turn = row.turn, session = row.session,
            certain = row.certain, name = row.name, item = row.item, at = row.at,
            short = names[row.thread], group = names[row.session] or "?",
            age = age, active = active, phase = phase(row.thread),
        }
        if active then
            view.recent = view.recent + 1
        end
    end
    if status == "ok" then
        view.quiet = #view.rows - view.recent
        table.sort(view.rows, function(a, b)
            if a.active ~= b.active then
                return a.active
            end
            return a.thread < b.thread
        end)
    end
    return view
end

local function newest(a, b)
    if a.at ~= b.at then
        return a.at > b.at
    end
    return (a.id or "") < (b.id or "")
end

function activity.membership(row)
    if row.certain then
        return "session", row.session
    end
    return "unassigned"
end

function activity.choices(view)
    local ids, groups, open, recent = {}, {}, {}, {}
    local all = { kind = "all", name = "All sessions", count = #view.rows }
    local unassigned = { kind = "unassigned", alias = "?", name = "Unassigned",
        count = 0, at = 0, outcome = "open" }
    for _, row in ipairs(view.rows) do
        local _, id = activity.membership(row)
        local group = unassigned
        if id then
            group = groups[id]
            if not group then
                group = { kind = "session", id = id, count = 0, at = 0, outcome = "open" }
                groups[id], ids[id] = group, true
                open[#open + 1] = group
            end
            if not group.thread or row.thread < group.thread then
                group.thread, group.name = row.thread, row.name
            end
        end
        group.count = group.count + 1
        if row.at <= view.sample then
            group.at = math.max(group.at, row.at)
        end
    end
    if unassigned.count > 0 then
        open[#open + 1] = unassigned
    end
    for _, entry in ipairs(view.sessions or {}) do
        local group = groups[entry.id]
        if group and entry.outcome == "open" then
            group.name = entry.name
        elseif not group and entry.outcome ~= "open" and entry.at > 0
            and entry.at <= view.sample and view.sample - entry.at < 86400 then
            recent[#recent + 1] = { kind = "session", id = entry.id, name = entry.name,
                count = 0, at = entry.at, outcome = entry.outcome }
            ids[entry.id] = true
        end
    end
    table.sort(open, newest)
    table.sort(recent, newest)
    local names = aliases(ids, true)
    local choices = { all }
    for _, list in ipairs({ open, recent }) do
        for _, choice in ipairs(list) do
            choice.alias = choice.alias or names[choice.id]
            choices[#choices + 1] = choice
        end
    end
    return choices
end

function activity.scope(view, choice, kind, id)
    if kind == "all" then
        return view
    end
    local scoped = { status = view.status, sample = view.sample, rows = {},
        recent = 0, quiet = 0, scope = choice, scope_kind = kind }
    for _, row in ipairs(view.rows) do
        local row_kind, row_id = activity.membership(row)
        if kind == row_kind and id == row_id then
            local copy = {}
            for key, value in pairs(row) do
                copy[key] = value
            end
            copy.group = choice and choice.alias or "?"
            scoped.rows[#scoped.rows + 1] = copy
            if view.status == "ok" then
                if row.active then
                    scoped.recent = scoped.recent + 1
                else
                    scoped.quiet = scoped.quiet + 1
                end
            end
        end
    end
    return scoped
end

return activity
