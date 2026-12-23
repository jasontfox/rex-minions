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
            or not (label(row.session, 128) or (row.session == "" and not row.certain))
            or not label(row.name, 16) or type(row.item) ~= "string" or not items[row.item]
            or not uint(row.at) or threads[row.thread] then
            return false
        end
        threads[row.thread] = true
        count = count + 1
    end
    return count == snapshot.count
end

local function aliases(rows)
    local ids, result, used = {}, {}, {}
    for _, row in ipairs(rows) do
        ids[row.thread] = true
        if row.session ~= "" then
            ids[row.session] = true
        end
    end
    local ordered = {}
    for id in pairs(ids) do
        ordered[#ordered + 1] = id
    end
    table.sort(ordered)
    for _, id in ipairs(ordered) do
        local prefix = id:sub(1, 4)
        if not used[prefix] then
            result[id] = prefix
            used[prefix] = true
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
    local view = { status = status, sample = sample, recent = 0, quiet = 0, rows = {} }
    if not source then
        return view
    end

    local names = aliases(source.rows)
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

return activity
