local panel = require("panel")

local function check()
    local now = 10000000
    local view = {status = "ok", sample = now - 1, recent = 4, quiet = 5, rows = {}}
    local samples = {
        {"Command", "❯", ">", 0, "mint"},
        {"Tool", "⚙", "*", 15, "mint"},
        {"File change", "✎", "/", 16, "amber"},
        {"Message", "✉", "@", 60, "amber"},
        {"Turn start", "▶", "+", 61, "muted"},
        {"Other", "◇", "?", nil, "muted"},
        {"Command", "❯", ">", -1, "muted"},
        {"Tool", "⚙", "*", nil, "muted"},
        {"Message", "✉", "@", math.huge, "muted"},
    }
    for i, sample in ipairs(samples) do
        view.rows[i] = {
            thread = "internal-" .. i, short = "id" .. i,
            group = i == 6 and "?" or "9bc2", certain = i ~= 5,
            name = "build_ios-signed", item = sample[1],
            phase = i - 1, age = sample[4], active = i < 5 or i >= 6,
        }
    end
    view.rows[6].at = 0
    view.rows[7].at = now + 1
    view.rows[9].at = math.huge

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

    local function check_rows(ascii, tick, motion)
        local result, lines, output = layout(80, 24, 1, motion, ascii, tick)
        local healthy = view.status == "ok"
        assert(result.moving == (healthy and motion), "animation scheduling")
        local headings = healthy and lines[3] or nil
        local pulses = ascii and {".", ":", "*", ":"} or {"▂", "▅", "█", "▅"}
        local i = 0
        for index, line in ipairs(lines) do
            if line:find("Build ios signed", 1, true) then
                i = i + 1
                local row, sample = view.rows[i], samples[i]
                local pulse = healthy and motion and i < 5 and pulses[(tick + row.phase) % 4 + 1] or " "
                local expected_icon = sample[ascii and 3 or 2]
                local prefix = expected_icon .. " " .. pulse .. " "
                local spans = result.lines[index]
                assert(line:sub(1, #prefix) == prefix, "incorrect pulse or icon: " .. line)
                assert(spans[1].text == expected_icon and spans[1].style == (healthy and sample[5] or "muted"),
                    "incorrect icon style: " .. line)
                assert(spans[3].text == pulse and spans[3].style == "muted", "incorrect pulse style: " .. line)
                local session = i == 5 and "9bc2?" or row.group
                assert(column(line, "Build ios signed") == 5
                    and column(line:sub(#prefix + 1), session) + 4 == 23, "misaligned row: " .. line)
                assert(line:gsub(" +$", ""):sub(-#session) == session, "session missing from row: " .. line)
                assert(not line:find(row.short, 1, true) and not line:find(row.item, 1, true)
                    and not line:match("%f[%d]%d+[smhd]%f[%W]"), "unexpected metadata: " .. line)
            end
        end
        assert(i == #samples, "missing task rows")
        assert(not output:find("LAST RECORD", 1, true) and not output:find("THREAD", 1, true))
        if healthy then
            assert(column(headings, "TASK") == 5 and column(headings, "SESSION") == 23)
            assert(output:find("Quiet / still open", 1, true))
            assert(not output:find("Recorded", 1, true) and not output:match("%f[%d]%d+[smhd]%f[%W]"))
        end
        return output
    end

    for _, ascii in ipairs({false, true}) do
        for tick = 0, 3 do
            check_rows(ascii, tick, true)
        end
        assert(check_rows(ascii, 0, false) == check_rows(ascii, 3, false), "reduced motion")
        for _, size in ipairs({{80, 24}, {60, 16}, {32, 16}, {24, 6}}) do
            local result, _, output = layout(size[1], size[2], 1, true, ascii, 0)
            assert(result.first == 1 and result.moving, "top row animates")
            assert(output:find("4 recent") and output:find("5 quiet"), "global counts")
            assert(output:find("m motion on", 1, true), "motion hint")
        end
        local narrow, lines = layout(24, 6, 4, true, ascii, 0)
        assert(narrow.first == 4 and narrow.moving and lines[5]:find("4/9", 1, true))
        assert(lines[1] == "All sessions" and lines[2]:find("4 recent")
            and not lines[2]:match("%d+[smhd]"), "compact header")
        local task = ascii and "Build ios~" or "Build ios…"
        assert(column(lines[3], task) == 5 and column(lines[4], task) == 5
            and column(lines[3], "9bc2") == 20 and column(lines[4], "9bc2?") == 20,
            "minimum dimensions preserve both session aliases")
        local bottom, _, tail = layout(24, 6, 999, true, ascii, 0)
        assert(bottom.first == 8 and not bottom.moving and tail:find("8/9", 1, true),
            "scroll clamps to final quiet rows")
        for _, size in ipairs({{23, 6}, {24, 5}}) do
            local small, _, hint = layout(size[1], size[2], 1, true, ascii, 0)
            assert(not small.moving and hint:find("Resize", 1, true), "below minimum")
        end

        view.status, view.sample = "stale", now - 7
        local stale = check_rows(ascii, 0, true)
        assert(stale:find("Updates paused", 1, true) and stale:find("last read 7s ago", 1, true)
            and not stale:find("4 recent", 1, true), "stale warning retains last read and suppresses counts")
        view.status = "error"
        assert(check_rows(ascii, 1, true):find("History unavailable", 1, true))
        view.status, view.sample = "ok", now - 1
        check_rows(ascii, 2, true)
    end
    -- Recolor without animation, preferring the timestamp over the cached age.
    view.rows[1].at = now - 15
    for _, color in ipairs({"mint", "amber"}) do
        local result = panel.layout(view, 80, 24, 1, false, false, 0, now + 0.75)
        assert(result.lines[4][1].style == color and not result.moving)
        view.rows[1].at = view.rows[1].at - 1
    end
    return {ok = true}
end

rex.block_type {
    name = "local.minionstest.layout",
    title = "Minions layout test",
    methods = {check = check},
}
