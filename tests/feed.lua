local activity = require("activity")

local expected_threads = {
    "same-prefix-A", "z-recent", "a-quiet", "b-future", "c-unknown", "same-prefix-B",
}

local function check_rows(view, threads)
    assert(type(view.rows) == "table" and #view.rows == #threads, "row count")
    for i, thread in ipairs(threads) do
        assert(view.rows[i].thread == thread, "ordered thread " .. i)
    end
end

local function check_degraded(view, previous)
    assert(view.recent == 0 and view.quiet == 0, "degraded counts")
    assert(view.sample == previous.sample, "retained sample")
    check_rows(view, expected_threads)
    for i, row in ipairs(view.rows) do
        local prior = previous.rows[i]
        assert(row.active == false, "degraded animation")
        for _, field in ipairs({ "thread", "turn", "session", "certain", "name",
            "item", "at", "short", "group", "phase" }) do
            assert(row[field] == prior[field], "retained field " .. field)
        end
    end
end

local function check_fresh(view)
    assert(view.status == "ok" and view.sample == 100, "fresh envelope")
    assert(view.recent == 2 and view.quiet == 4, "fresh counts")
    check_rows(view, expected_threads)
    local aliases = {}
    for i, row in ipairs(view.rows) do
        assert(row.active == (i <= 2), "recent flag")
        assert(type(row.short) == "string" and #row.short > 0 and #row.short <= 4, "thread alias")
        assert(not aliases[row.short], "unique thread aliases")
        aliases[row.short] = true
        assert(type(row.phase) == "number" and row.phase % 1 == 0
            and row.phase >= 0 and row.phase <= 3, "phase range")
    end
    local first, second = view.rows[1], view.rows[2]
    assert(first.age == 60 and second.age == 5 and view.rows[3].age == 61, "age boundaries")
    assert(first.turn == "turn" and first.session == "same-session-A"
        and first.certain == true and first.name == "Main" and first.item == "Command"
        and first.at == 45, "wire fields")
    assert(type(first.group) == "string" and #first.group > 0 and #first.group <= 4, "session alias")
    assert(first.group == second.group, "shared session alias")
    local other_group = view.rows[6].group
    assert(type(other_group) == "string" and #other_group > 0 and #other_group <= 4
        and other_group ~= first.group and other_group ~= "?", "distinct session alias")
    assert(first.group ~= "?" and view.rows[5].group == "?", "unknown session alias")
    assert(not aliases[first.group] and not aliases[other_group], "aliases unique across threads and sessions")
    assert(view.rows[5].age == nil, "unknown age")
end

rex.block_type {
    name = "local.minions.feed_test",
    title = "Feed contract test",
    options = { path = "string" },
    methods = {
        check = {
            args = { case = "string", now = "number", status = "string" },
            run = function(self, args)
                local previous = self.cache.view
                local view = activity.read(self.options.path, previous, args.now)
                assert(type(view) == "table" and view ~= previous, "new view")
                assert(view.status == args.status, "status for " .. args.case .. ": " .. tostring(view.status))
                if args.case == "initial" then
                    assert(view.recent == 0 and view.quiet == 0, "initial error counts")
                    check_rows(view, {})
                elseif args.case == "fresh" then
                    check_fresh(view)
                    if previous and #previous.rows > 0 then
                        local prior_rows = {}
                        for _, row in ipairs(previous.rows) do
                            prior_rows[row.thread] = row
                        end
                        for _, row in ipairs(view.rows) do
                            local prior = prior_rows[row.thread]
                            assert(row.short == prior.short and row.group == prior.group
                                and row.phase == prior.phase, "stable row identity")
                        end
                    end
                elseif args.case == "empty" then
                    assert(view.sample == args.now and view.recent == 0 and view.quiet == 0, "empty envelope")
                    check_rows(view, {})
                elseif args.case == "watcher" then
                    assert(view.sample == args.now and view.recent == 1 and view.quiet == 0, "watcher envelope")
                    check_rows(view, { "fixture-root" })
                    local row = view.rows[1]
                    assert(row.turn == "fixture-turn" and row.session == "fixture-session"
                        and row.certain == true and row.name == "Main" and row.item == "Command"
                        and row.active == true and row.age >= 0 and row.age <= 60, "watcher row")
                else
                    check_degraded(view, previous)
                    if args.case == "stale" then
                        assert(view.rows[1].age == 61, "retained row age advances without a new sample")
                    end
                end
                self.cache.view = view
                return view
            end,
        },
    },
}
