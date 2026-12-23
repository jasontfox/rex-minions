local panel = {}

local bars = { "▂▅█▃", "▅█▃▂", "█▃▂▅", "▃▂▅█" }
local stars = { "*   ", " *  ", "  * ", "   *" }
local agent_field = "%-6s  "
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

local function row_lines(lines, row, width, healthy, motion, ascii, tick, now)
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
    local name = (row.name or "Agent"):sub(1, 6)
    local group = row.group
    if not row.certain and group ~= "?" then
        group = group .. "?"
    end

    local spans, add = line(width)
    lines[#lines + 1] = spans
    add(pulse, recent and "mint" or "muted")
    add("  ")
    local left = pulse .. "  "
    if width >= 32 then
        local name_field = agent_field:format(name)
        add(name_field, healthy and "bold" or "muted")
        left = left .. name_field
    end
    local thread = width >= 60 and thread_field:format(row.short) or row.short
    add(thread, "muted")
    left = left .. thread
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
    if healthy then
        local counts = ("%d recent   %d quiet"):format(view.recent, view.quiet)
        if width < 32 then
            append(scope .. separator .. sampled, "bold")
            if cells(counts) > width then
                counts = ("%d recent %d quiet"):format(view.recent, view.quiet)
            end
            append(counts)
        else
            append("CODEX", "bold", counts)
            append(scope, "muted", "Recorded" .. separator .. sampled, "muted")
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

    if #rows == 0 then
        if healthy then
            append("No open turns recorded", "muted")
        end
        return result
    end

    if width >= 60 then
        local headings = "      " .. agent_field:format("AGENT") .. thread_field:format("THREAD")
            .. session_field:format("SESSION") .. "LAST RECORD"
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
        local moving = row_lines(lines, row, width, healthy, motion, ascii, tick, now)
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
        append(toggle, "muted")
    else
        local hint = position .. "   " .. scroll
        if cells(hint) + cells(toggle) >= width then
            hint = position
        end
        append(hint, "muted", toggle, "muted")
    end
    return result
end

return panel
