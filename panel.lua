local panel = {}

local icons = {
    Command = { "❯", ">" },
    Tool = { "⚙", "*" },
    ["File change"] = { "✎", "/" },
    Message = { "✉", "@" },
    ["Turn start"] = { "▶", "+" },
    Other = { "◇", "?" },
}
local bars = { "▂", "▅", "█", "▅" }
local stars = { ".", ":", "*", ":" }

-- Panel text uses ASCII and single-cell glyphs, so each UTF-8 character is one cell.
local function cells(text)
    local _, count = text:gsub("[^\128-\191]", "")
    return count
end

local function clip(text, width)
    local start = text:find("[^\128-\191]", 1)
    for _ = 1, width do
        if not start then
            return text
        end
        start = text:find("[^\128-\191]", start + 1)
    end
    return start and text:sub(1, start - 1) or text
end

function panel.task_label(name)
    return (name:gsub("[-_]", " "):gsub("[A-Za-z]", string.upper, 1))
end

local function line(width)
    local spans = {}
    local function add(text, style)
        if width > 0 and text ~= "" then
            text = clip(text, width)
            spans[#spans + 1] = { text = text, style = style or "plain" }
            width = width - cells(text)
        end
    end
    return spans, add
end

local function age_label(age)
    if age == nil or age < 0 then
        return "?"
    elseif age < 60 then
        return ("%ds"):format(math.floor(age))
    elseif age < 3600 then
        return ("%dm"):format(math.floor(age / 60))
    elseif age < 86400 then
        return ("%dh"):format(math.floor(age / 3600))
    elseif age >= 100 * 86400 then
        return "99d+"
    end
    return ("%dd"):format(math.floor(age / 86400))
end

local function gap(width, left, right)
    return (" "):rep(math.max(1, width - cells(left) - cells(right)))
end

local outcomes = {
    completed = "Completed", interrupted = "Interrupted", failed = "Failed", seen = "Last seen",
}

local function task_row(row, width, healthy, motion, ascii, tick, now, sample)
    local age = row.age
    if row.at ~= nil then
        if type(row.at) == "number" and row.at > 0 and row.at <= sample then
            age = now - row.at
        else
            age = nil
        end
    end
    local color = "muted"
    if healthy and type(age) == "number" and age >= 0 and age < math.huge then
        age = math.floor(age)
        if age <= 15 then
            color = "mint"
        elseif age <= 60 then
            color = "amber"
        end
    end

    local moving = color ~= "muted" and row.active and motion
    local pulse = moving and (ascii and stars or bars)[(tick + row.phase) % 4 + 1] or " "
    local icon = (icons[row.item] or icons.Other)[ascii and 2 or 1]
    local group = row.group
    if not row.certain and group ~= "?" then
        group = group .. "?"
    end

    local spans, add = line(width)
    add(icon, color)
    add(" ")
    add(pulse, "muted")
    add(" ")
    add(panel.task_label(row.name or "Agent"), healthy and "bold" or "muted")
    return spans, group, moving
end

function panel.layout(view, width, height, first, motion, ascii, tick, now, installation_hint)
    local lines = {}
    local result = { lines = lines, first = 1, moving = false }
    local function append(text, style, right, right_style)
        local spans, add = line(width)
        lines[#lines + 1] = spans
        add(text, style)
        if right then
            add(gap(width, text, right))
            add(right, right_style)
        end
    end

    if width < 24 or height < 6 then
        if height > 0 then
            append(ascii and "Resize to 24 x 6" or "Resize to 24 × 6", "muted")
        end
        return result
    end

    local rows = view and view.rows or {}
    local healthy = view and view.status == "ok"
    local separator = ascii and " / " or " · "
    local scope = "All sessions"
    local detail
    if view and view.scope_kind then
        if view.scope then
            scope = view.scope.alias .. " " .. panel.task_label(view.scope.name)
            if #rows == 0 then
                detail = outcomes[view.scope.outcome]
            end
        elseif view.scope_kind == "unassigned" then
            scope = "? Unassigned"
        else
            scope = "Session unavailable"
            if #rows == 0 then
                if width >= cells(scope .. separator .. "a all") then
                    scope = scope .. separator .. "a all"
                else
                    detail = "a all"
                end
            end
        end
    end
    if healthy then
        local recent = ("%d recent"):format(view.recent)
        local quiet = ("%d quiet"):format(view.quiet)
        local count_gap = "   "
        local counts = recent .. count_gap .. quiet
        local inline = cells(scope) + cells(counts) < width
        if not inline and cells(scope) + cells(recent) + cells(quiet) + 1 < width then
            count_gap = " "
            counts = recent .. count_gap .. quiet
            inline = true
        end
        if not inline then
            append(scope, "bold")
            if cells(counts) > width then
                count_gap = " "
            end
        end
        local spans, add = line(width)
        lines[#lines + 1] = spans
        if inline then
            add(scope, "bold")
            add(gap(width, scope, counts))
        end
        add(recent, "recent")
        add(count_gap)
        add(quiet, "muted")
    else
        append(scope, "bold")
        if not view then
            append(ascii and "Reading Codex history..." or "Reading Codex history…", "muted")
        elseif view.status == "stale" then
            local detail = width >= 40 and "last read " or ""
            local warning = "Updates paused"
            if view.sample > 0 then
                warning = warning .. separator .. detail .. age_label(now - view.sample) .. " ago"
            end
            append(warning, "amber")
        else
            local warning = width >= 32 and "History unavailable" .. separator .. "retrying"
                or "History unavailable"
            append(installation_hint or warning, "amber")
        end
    end

    if detail then
        append(detail, "muted")
    end
    if #rows == 0 then
        if healthy then
            append("No open turns recorded", "muted")
        end
        append(view and view.scope_kind and "s sessions   a all" or "s sessions", "muted")
        return result
    end

    local footer_height = width < 32 and 2 or 1
    local body_height = height - #lines - footer_height
    local capacity = math.floor(body_height / 2)
    result.first = math.max(1, math.min(first, #rows - capacity + 1))
    local last = math.min(#rows, result.first + capacity - 1)
    local visible = last - result.first + 1
    local extra = body_height - 2 * visible
    local divider
    if extra > 0 and healthy then
        for index = result.first + 1, last do
            if not rows[index].active and rows[index - 1].active then
                divider = index
                extra = extra - 1
                break
            end
        end
    end
    local gaps = visible - (divider and 2 or 1)
    local separate_tasks = extra >= gaps
    local surplus = extra - gaps
    if surplus >= 2 then
        append("")
        extra = extra - 1
    end
    for index = result.first, last do
        if index == divider then
            if surplus >= 3 then
                append("")
                extra = extra - 1
            end
            append(width >= 32 and "Quiet / still open" or "Quiet", "muted")
        elseif index > result.first and separate_tasks then
            append("")
            extra = extra - 1
        end
        local spans, group, moving = task_row(rows[index], width, healthy, motion, ascii, tick, now, view.sample)
        lines[#lines + 1] = spans
        local subtitle, add = line(width)
        add("      ")
        add(group, "subtitle")
        lines[#lines + 1] = subtitle
        result.moving = result.moving or moving
    end
    for _ = 1, extra do
        append("")
    end

    local position = ("%d/%d"):format(result.first, #rows)
    local scroll = ascii and "Up/Dn scroll" or "↑↓ scroll"
    local toggle = motion and "m motion on" or "m motion off"
    if width < 32 then
        append(position .. "   " .. scroll, "muted")
        append(toggle, "muted", "s sessions", "muted")
    else
        local hint = position .. "   " .. scroll
        toggle = "s sessions  " .. toggle
        if cells(hint) + cells(toggle) >= width - 1 then
            hint = position
        end
        append(hint, "muted", toggle, "muted")
    end
    return result
end

function panel.picker(view, picker, width, height, ascii, now, installation_hint)
    if width < 24 or height < 6 then
        return panel.layout(view, width, height, 1, false, ascii, 0, now)
    end

    local lines = {}
    local function append(text, style, right)
        local spans, add = line(width)
        lines[#lines + 1] = spans
        if right then
            text = clip(text, width - cells(right) - 1)
        end
        add(text, style)
        if right then
            add(gap(width, text, right))
            add(right, style)
        end
    end

    local separator = ascii and " / " or " · "
    local scope = view.scope and view.scope.alias .. " " .. panel.task_label(view.scope.name)
        or (view.scope_kind and "Unavailable" or "All sessions")
    if view.scope_kind == "unassigned" then
        scope = "Unassigned"
    end
    local title, style = "Sessions", "bold"
    if view.status == "stale" then
        title, style = "Updates paused", "amber"
    elseif view.status == "error" then
        title, style = installation_hint or (width < 32 and "Feed error" or "History unavailable"), "amber"
    end
    append(title .. separator .. scope, style)
    append("Search: " .. picker.query:sub(-(width - 8)), "muted")
    local selected, matches = picker.index, picker.matches
    local headings = height >= 10
    local capacity = height - (headings and 6 or 4)
    local first = math.max(1, math.min(picker.first, #matches - capacity + 1))
    if selected then
        first = math.max(selected - capacity + 1, math.min(first, selected))
    end
    local previous
    for index = first, math.min(#matches, first + capacity - 1) do
        local choice = matches[index]
        local group = choice.kind ~= "all" and (choice.outcome == "open" and "Open" or "Recent")
        if headings and group and group ~= previous then
            append(group, "muted")
        end
        previous = group
        local marker = index == selected and "> " or "  "
        local alias = choice.alias and ("%-4s "):format(choice.alias) or ""
        local right = outcomes[choice.outcome]
        if choice.outcome == "open" or choice.kind == "all" then
            right = ("%d open"):format(choice.count)
        end
        append(marker .. alias .. panel.task_label(choice.name),
            index == selected and "bold" or "plain", right)
    end
    if #matches == 0 then
        append("No matches", "muted")
    end
    while #lines < height - 2 do
        append("")
    end
    local position = ("%d/%d"):format(selected or 0, #matches)
    if not picker.recent_available then
        position = position .. " Recent unavailable"
    elseif not selected and #matches > 0 then
        position = position .. " Move to select"
    end
    append(position, "muted")
    local keys
    if width >= 40 then
        keys = (ascii and "Up/Dn" or "↑↓") .. " move   Enter select   Esc cancel"
    elseif ascii then
        keys = "Up/Dn  Enter  Esc"
    else
        keys = "↑↓ move  Enter  Esc"
    end
    append(keys, "muted")
    return { lines = lines, first = first, moving = false }
end

return panel
