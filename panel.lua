local panel = {}

local bars = { "▂▅█▃", "▅█▃▂", "█▃▂▅", "▃▂▅█" }
local stars = { "*   ", " *  ", "  * ", "   *" }
local thread_field = "%-6s  "
local session_field = "%-7s  "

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

local function outcome_text(choice, now)
    local outcome = outcomes[choice.outcome]
    if outcome then
        return outcome .. " " .. age_label(now - choice.at)
    end
end

local function row_lines(lines, row, width, task_width, healthy, motion, ascii, tick, now)
    local age = row.age
    if age ~= nil and row.at then
        age = now - row.at
    end
    local recent = healthy and row.active and age ~= nil and age >= 0 and age <= 60
    local moving = recent and motion
    local pulse
    if moving then
        pulse = (ascii and stars or bars)[(tick + row.phase) % 4 + 1]
    elseif recent then
        pulse = ascii and "+   " or "◆   "
    else
        pulse = ascii and "...." or "····"
    end

    local age_text = age_label(age)
    local name = panel.task_label(row.name or "Agent"):sub(1, task_width)
    local group = row.group
    if not row.certain and group ~= "?" then
        group = group .. "?"
    end

    local spans, add = line(width)
    lines[#lines + 1] = spans
    add(pulse, recent and "mint" or "muted")
    add("  ")
    local task = name .. (" "):rep(task_width - #name + 2)
    add(task, healthy and "bold" or "muted")
    local thread = width >= 60 and thread_field:format(row.short) or row.short
    add(thread, "muted")
    local left = pulse .. "  " .. task .. thread
    if width >= 60 then
        local group_field = session_field:format(group)
        add(group_field, "muted")
        add(row.item, healthy and "plain" or "muted")
        left = left .. group_field .. row.item
    end
    add(gap(width, left, age_text))
    add(age_text, healthy and "plain" or "muted")

    if width < 60 then
        spans, add = line(width)
        lines[#lines + 1] = spans
        local separator = ascii and " / " or " · "
        local indent = math.min(6, width - cells(group .. separator .. row.item))
        add((" "):rep(indent) .. group, "muted")
        add(separator, "muted")
        add(row.item, healthy and "plain" or "muted")
    end
    return moving
end

function panel.layout(view, width, height, first, motion, ascii, tick, now)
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
    local sampled = view and age_label(now - view.sample)
    local scope = "All sessions"
    local detail
    if view and view.scope_kind then
        if view.scope then
            scope = view.scope.alias .. " " .. panel.task_label(view.scope.name)
            detail = outcome_text(view.scope, now)
        elseif view.scope_kind == "unassigned" then
            scope = "? Unassigned"
        else
            scope = "Session unavailable"
            if width >= cells(scope .. separator .. "a all") then
                scope = scope .. separator .. "a all"
            else
                detail = "a all"
            end
        end
    end
    if healthy then
        local counts = ("%d recent   %d quiet"):format(view.recent, view.quiet)
        if width < 32 then
            local header = scope .. separator .. sampled
            append(cells(header) <= width and header or scope, "bold")
            if cells(counts) > width then
                counts = ("%d recent %d quiet"):format(view.recent, view.quiet)
            end
            append(counts)
        else
            append("CODEX", "bold", counts)
            local record = "Recorded" .. separator .. sampled
            if cells(scope) + cells(record) < width then
                append(scope, "muted", record, "muted")
            else
                append(scope, "muted")
            end
        end
    else
        append(scope, "bold")
        if not view then
            append(ascii and "Reading Codex history..." or "Reading Codex history…", "muted")
        elseif view.status == "stale" then
            local detail = width >= 40 and "last read " or ""
            local warning = "Updates paused"
            if view.sample > 0 then
                warning = warning .. separator .. detail .. sampled .. " ago"
            end
            append(warning, "amber")
        else
            local warning = width >= 32 and "History unavailable" .. separator .. "retrying"
                or "History unavailable"
            append(warning, "amber")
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

    local thread_heading = thread_field:format("THREAD")
    local session_heading = session_field:format("SESSION")
    local record_heading = "LAST RECORD"
    -- Reserve the pulse, task padding, and a gap before the four-cell age.
    local reserved = 6 + 2 + 1 + 4
    if width >= 60 then
        reserved = reserved + #thread_heading + #session_heading + #record_heading
    else
        reserved = reserved + 4 -- Thread aliases occupy at most four cells.
    end
    local task_width = math.min(16, width - reserved)
    if width >= 60 then
        local headings = "      TASK" .. (" "):rep(task_width - 4 + 2)
            .. thread_heading .. session_heading .. record_heading
        append(headings, "muted", "AGE", "muted")
    end
    local row_height = width >= 60 and 1 or 2
    local footer_height = width < 32 and 2 or 1
    local body_height = height - #lines - footer_height
    local capacity = math.floor(body_height / row_height)
    result.first = math.max(1, math.min(first, #rows - capacity + 1))
    local last = math.min(#rows, result.first + capacity - 1)
    local extra = body_height - (last - result.first + 1) * row_height
    for index = result.first, last do
        local row = rows[index]
        if extra > 0 and healthy and index > result.first
            and not row.active and rows[index - 1].active then
            append(width >= 60 and "Quiet / still open" or "Quiet", "muted")
            extra = extra - 1
        end
        local moving = row_lines(lines, row, width, task_width, healthy, motion, ascii, tick, now)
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
        if cells(hint) + cells(toggle) >= width then
            hint = position
        end
        append(hint, "muted", toggle, "muted")
    end
    return result
end

function panel.picker(view, picker, width, height, ascii, now)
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
        title, style = width < 32 and "Feed error" or "History unavailable", "amber"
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
        local right = outcome_text(choice, now)
        if choice.outcome == "open" then
            right = ("%d open %s"):format(choice.count, age_label(choice.at > 0 and now - choice.at or nil))
        elseif choice.kind == "all" then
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
