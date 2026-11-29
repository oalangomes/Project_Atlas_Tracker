const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const ts = require("typescript");

// Exercise the real render functions with controllable response order, without starting the watcher.
const root = path.join(__dirname, "..");
const {files} = JSON.parse(fs.readFileSync(path.join(root, "tsconfig.json"), "utf8"));
const sources = files.filter(file => file !== "src/app.ts")
    .map(file => fs.readFileSync(path.join(root, file), "utf8")).join("\n");
const {outputText} = ts.transpileModule(sources, {compilerOptions: {target: ts.ScriptTarget.ES2022}});

function app() {
    const page = {innerHTML: "", scrollTop: 0};
    const requests = [];
    const context = vm.createContext({
        URLSearchParams, document: {querySelector: () => page},
        read(path, options) {
            return new Promise((resolve, reject) => requests.push({path, options, resolve, reject}));
        },
    });
    vm.runInContext(outputText, context);
    const run = code => vm.runInContext(code, context);
    run(`api = read; bindContent = () => {}; applyIcons = () => {};
        Object.assign(state, {careerId: 1, snapshotId: 113, careers: [{id: 1}],
            snapshots: [{id: 113, season_index: 0}, {id: 119, season_index: 0}]});`);
    return {page, requests, run};
}

test("a basic result renders its score and separates unknown appearances without contacting the commission", async () => {
    const {page, requests, run} = app();
    run('state.route = "match"; state.routeData = {id: 17};');
    const render = run("renderMatch(() => true)");
    page.querySelectorAll = () => [];
    requests[0].resolve({
        snapshot: {id: 113, managed_team_ea_id: 2},
        match: {fixture_id: 17, is_completed: 1, date: "2026-03-20", home_score: 0, away_score: 1,
            home_team_ea_id: 1, away_team_ea_id: 2, home_team_name: "Home", away_team_name: "Away"},
        performances: [{player_ea_id: 23, display_name: "Known", match_team_ea_id: 2, minutes_played: 90, rating: 8},
            {player_ea_id: 24, display_name: "Unknown", match_team_ea_id: null, minutes_played: 18, rating: 6}],
    });
    await render;
    assert.equal(requests.length, 1);
    assert.match(page.innerHTML, /fixture-score">0 : 1/);
    assert.match(page.innerHTML, /data-match-performance-panel="unknown"[^>]*>[\s\S]*?Unknown/);
    assert.doesNotMatch(page.innerHTML.split('data-match-performance-panel="unknown"')[1], /data-mode="match_player"/);
    assert.match(page.innerHTML, /data-mode="match_player"[\s\S]*?data-player-ea-id="23"/);
    assert.doesNotMatch(page.innerHTML, /data-coach-diary|data-commission-followup/);
});

for (const cached of [true, false]) {
    test(`explicit individual analysis ${cached ? "reuses saved evidence" : "requests only this appearance"}`, async () => {
        const {requests, run} = app();
        const reading = run('openRequestedReport(1, {snapshot_id:113, mode:"match_player", fixture_id:17, player_ea_id:23}, true, () => true)');
        assert.equal(requests[0].path, "/api/careers/1/commission/report-cache?snapshot_id=113&mode=match_player&fixture_id=17&player_ea_id=23");
        const result = {available:true, report:{summary:{text:"Recorded result", model_generated:false}},
            review_required:true, validation:{rejected_claims:1, rejected_claim_details:[{text:"Discarded finding"}]}};
        requests[0].resolve(cached ? {state:"ready", result} : {state:"missing"});
        if (!cached) {
            await new Promise(resolve => setImmediate(resolve));
            assert.equal(requests[1].path, "/api/careers/1/commission/report-jobs");
            assert.deepEqual(JSON.parse(requests[1].options.body), {snapshot_id:113,mode:"match_player",fixture_id:17,player_ea_id:23});
            requests[1].resolve({status:"complete", result});
        }
        const data = await reading;
        const card = run(`commissionReportMarkup(${JSON.stringify(data)})`);
        assert.equal(requests.length, cached ? 1 : 2);
        assert.match(card, /Recorded result/);
        assert.match(card, /Resumo pelos dados do jogo/);
        assert.doesNotMatch(card, /Discarded finding|data-commission-followup/);
    });
}

test("opening another player returns to Overview with his recorded minutes, rating and observed position", async () => {
    const {page, requests, run} = app();
    run('state.route = "player"; state.playerTab = "commission"; state.routeData = {id:23}');
    const rendered = run("renderPlayer(() => true)");
    requests[0].resolve({snapshot:{career_date:"2026-03-20"}, player:{ea_player_id:23,display_name:"Player"},
        totals:{}, history:[], performances:[{fixture_id:17, date:"2026-03-18", minutes_played:90, rating:8,
            actual_position:"RB", actual_position_source:"career_playerlastmatchhistory_latest_match"}]});
    await rendered;
    assert.equal(run("state.playerTab"), "overview");
    assert.equal(requests.length, 1);
    assert.match(page.innerHTML, /Última atuação registrada/);
    assert.match(page.innerHTML, /data-match="17"/);
    assert.match(page.innerHTML, /8,0/);
    assert.match(page.innerHTML, />RB</);
});

test("the match table preserves distinct sources and missing values", () => {
    const {run} = app();
    const value = run("appearanceValue(90, 91, 0)");
    assert.match(value, /90.*Histórico da carreira/s);
    assert.match(value, /MatchStats · 91/);
    assert.equal(run("appearanceValue(null, 8.1, 1)"), "8,1");
    assert.equal(run("appearanceValue(null, null, 1)"), "–");
    assert.match(run('matchComparisonRow("Shots", null, 0)'), /class="left">–<.*<strong>0<\/strong>/s);
});
