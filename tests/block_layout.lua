local panel = require("panel")

local function check()
    local now = 10000000
    local view = {status = "ok", sample = now - 1, recent = 3, quiet = 1, rows = {}}
    for i, alias in ipairs({"7a61", "1e03", "3bd9", "f091"}) do
        view.rows[i] = {
            thread = alias .. "-fixture", short = i == 3 and "3b" or alias,
            group = i == 3 and "?" or "9bc2",
            certain = i ~= 4, name = "build_ios-signed",
            item = i == 4 and "File change" or "Command",
            phase = i - 1, age = i == 4 and 100 * 86400 or i, active = i < 4,
        }
    end

    local function layout(width, height, first, motion, ascii, tick)
        local result = panel.layout(view, width, height, first, motion, ascii, tick, now)
        assert(#result.lines <= height, "layout exceeds height")
        if width >= 24 and height >= 6 then
            assert(#result.lines == height, "agent layout height")
        end
        local lines = {}
        for _, line in ipairs(result.lines) do
            local pieces = {}
            for _, span in ipairs(line) do
                assert(({plain=true, bold=true, muted=true, mint=true, amber=true})[span.style],
                    "unknown span style")
                if ascii then
                    assert(not span.text:find("[^ -~]"), "non-printable ASCII fallback")
                end
                pieces[#pieces + 1] = span.text
            end
            local line_text = table.concat(pieces)
            assert(utf8.len(line_text) <= width, "layout exceeds cell budget")
            lines[#lines + 1] = line_text
        end
        return result, lines, table.concat(lines, "\n")
    end

    local function column(line, value)
        local start = assert(line:find(value, 1, true), "missing " .. value)
        return utf8.len(line:sub(1, start - 1)) + 1
    end

    for _, ascii in ipairs({false, true}) do
        local _, lines = layout(60, 8, 1, true, ascii, 0)
        local headings = lines[3]
        for i, row in ipairs(view.rows) do
            local line = lines[i + 3]
            local group = i == 4 and "9bc2?" or row.group
            assert(column(line, "Build ios signed") == column(headings, "TASK")
                and column(line, row.short) == column(headings, "THREAD")
                and column(line, group) == column(headings, "SESSION")
                and column(line, row.item) == column(headings, "LAST RECORD"),
                "row fields align with headings")
            local age = i == 4 and "99d+" or i .. "s"
            assert(line:sub(-#age) == age and utf8.len(line) == 60, "age fits at right edge")
        end
    end

    for _, size in ipairs({{80, 24}, {60, 16}, {32, 16}, {24, 6}}) do
        local result, _, output = layout(size[1], size[2], 1, true, false, 0)
        assert(result.first == 1 and result.moving, "top row animates")
        assert(output:find("3 recent") and output:find("1 quiet"), "global counts")
        assert(output:find("m motion on", 1, true), "motion hint")
        layout(size[1], size[2], 1, true, true, 0)
    end

    local frames = {"▂▅█▃", "▅█▃▂", "█▃▂▅", "▃▂▅█"}
    for tick = 0, 3 do
        local _, lines = layout(80, 24, 1, true, false, tick)
        for i, row in ipairs(view.rows) do
            local pulse = i < 4 and frames[(tick + row.phase) % 4 + 1] or "····"
            local found = false
            for _, line in ipairs(lines) do
                if line:find(row.short, 1, true) and line:find(pulse, 1, true) then
                    found = true
                end
            end
            assert(found, "pulse and thread at frame " .. tick .. " for " .. row.short)
        end
    end

    local _, _, frozen = layout(80, 24, 1, false, false, 0)
    local stopped, _, same = layout(80, 24, 1, false, false, 3)
    assert(not stopped.moving and same == frozen and same:find("◆", 1, true), "reduced motion")
    assert(same:find("99d+", 1, true), "age cap")
    local narrow, lines = layout(24, 6, 2, true, false, 0)
    assert(narrow.first == 2 and narrow.moving, "one-row scrolling")
    assert(lines[1]:find("All sessions", 1, true) and lines[2]:find("3 recent")
        and lines[3]:find("Build ios…", 1, true) and lines[3]:find("2s", 1, true)
        and lines[4]:find("1e03 9bc2 · Command", 1, true)
        and lines[5]:find("2/4", 1, true) and lines[6]:find("m motion on", 1, true),
        "minimum dimensions and row structure")
    local _, ascii_lines = layout(24, 6, 2, true, true, 0)
    assert(ascii_lines[3]:find("Build ios~", 1, true)
        and ascii_lines[4]:find("1e03 9bc2 / Command", 1, true), "ASCII compact row")
    local bottom, _, tail = layout(24, 6, 999, true, false, 0)
    assert(bottom.first == 4 and not bottom.moving and tail:find("99d+", 1, true)
        and tail:find("f091 9bc2? · File change", 1, true), "scroll clamps to final quiet row")

    for _, size in ipairs({{23, 6}, {24, 5}}) do
        local small, _, hint = layout(size[1], size[2], 1, true, false, 0)
        assert(not small.moving and hint:find("Resize", 1, true), "below minimum")
    end

    view.status = "stale"
    local stale, _, output = layout(80, 24, 1, true, false, 0)
    assert(not stale.moving and output:find("Updates paused", 1, true)
        and not output:find("3 recent") and output:find("f091", 1, true),
        "stale warning retains rows and suppresses counts")
    return {ok = true}
end

rex.block_type {
    name = "local.minionstest.layout",
    title = "Minions layout test",
    methods = {check = check},
}
