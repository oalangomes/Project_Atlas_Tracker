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

test("pre-match explains the GER, comparable form and the actual XI change around a final", () => {
    const {run} = app();
    const context = {league_calendar_order: 22};
    const recommendation = {approach: 'rotation', factor: 'final_priority', opponent_overall_gap: 4.5,
        team_form: {sample: 4, own_points: 10, opponent_points: 4},
        priority_final: {competition_name: 'Carabao Cup', days: 3, side: 'after'}};
    const data = {match: {competition_name: 'EFL Championship'}, preMatch: {selectionContext: context,
        recommendation, suggestedLineup: null}};
    const preview = run(`previewMatchContext(${JSON.stringify(data)},120,"Plymouth","Burnley")`);
    assert.match(preview, /Rotação seletiva pela final/);
    assert.match(preview, /Final confirmada · Carabao Cup · 3 dias depois do jogo de liga/);
    assert.match(preview, /Burnley \+4,5/);
    assert.match(preview, /Plymouth 10 × 4 Burnley · pontos de forma · 4 jogos/);
    const change = {out_id: 4, out_name: 'Titular <4>', in_id: 8, in_name: 'Reserva',
        out_minutes: 90, in_minutes: 20, load_window: 'final'};
    const xi = {shape: '4-3-3', approach: 'rotation', factor: 'final_priority', rotation_changes: [change],
        players: [{player_ea_id: 8, name: 'Reserva', slot: 'CM', reason: 'recent_load', rotation_change: change}]};
    const lineup = run(`suggestedLineupMarkup(${JSON.stringify(xi)},${JSON.stringify(context)})`);
    assert.match(lineup, /Sai Titular &lt;4&gt; \(90\) · Entra Reserva \(20\) · min registrados na final/);
    assert.doesNotMatch(lineup, /XI de referência mantido/);
    xi.rotation_changes = [];
    xi.players[0].rotation_change = undefined;
    assert.match(run(`suggestedLineupMarkup(${JSON.stringify(xi)},{})`), /XI de referência mantido/);
});

test("performance records preview and complete frames separately and cancels stale frame attribution", () => {
    const {run} = app();
    run(`let perfTime=0; const frames=[];
        const collector=new AtlasPerformanceCollector(()=>perfTime, callback=>frames.push(callback));
        const firstRun=collector.begin({route:"squad",careerId:1,snapshotId:113});
        perfTime=10; collector.first(firstRun); collector.defer(firstRun);
        collector.finish(firstRun);`);
    assert.equal(run('collector.runs[0].firstDataDomMs'),10);
    assert.equal(run('collector.runs[0].completeDomMs'),null);
    run('perfTime=16; frames.shift()(); perfTime=40; collector.finish(firstRun,"ready",true)');
    assert.equal(run('collector.runs[0].firstDataFrameMs'),16);
    assert.equal(run('collector.runs[0].completeDomMs'),40);
    run('collector.begin({route:"match",careerId:1,snapshotId:113});perfTime=50;frames.shift()()');
    assert.equal(run('collector.runs[0].completeFrameMs'),null);
});

test("performance keeps failed and superseded work out of successful or visible frame timings", () => {
    const {run}=app();
    run(`let perfTime=0; const frames=[];
        const collector=new AtlasPerformanceCollector(()=>perfTime, callback=>frames.push(callback),()=>true);
        const old=collector.begin({route:"squad",careerId:1,snapshotId:113});
        const next=collector.begin({route:"club",careerId:1,snapshotId:119});
        perfTime=30;collector.first(old);collector.finish(old);
        collector.finish(next,"error");frames.shift()();`);
    assert.equal(run('collector.runs[0].outcome'),'superseded');
    assert.equal(run('collector.runs[0].firstDataDomMs'),null);
    assert.equal(run('collector.runs[1].outcome'),'error');
    assert.equal(run('collector.runs[1].firstDataDomMs'),null);
    assert.equal(run('collector.runs[1].completeFrameMs'),null);
});

test("performance associates requests with their initiating view and excludes secrets and bodies", () => {
    const {run}=app();
    run(`let perfTime=0;const collector=new AtlasPerformanceCollector(()=>perfTime,()=>{});
        collector.begin({route:"match",careerId:1,snapshotId:113});
        const finish=collector.request("/api/snapshots/113/matches/4?token=secret&q=private&view=summary","network");
        collector.begin({route:"squad",careerId:1,snapshotId:119});
        perfTime=10;finish(200,0);`);
    const data=JSON.parse(run('collector.export()'));
    assert.equal(data.runs[0].requests[0].path,'/api/snapshots/113/matches/4?view=summary');
    assert.equal(data.runs[0].requests[0].bytes,0);
    assert.equal(data.runs[0].requests[0].elapsedMs,10);
    assert.equal(data.runs[1].requests.length,0);
    assert.equal(run('collector.request("/api/settings/llm", "network")'),undefined);
    assert.doesNotMatch(run('collector.export()'),/secret|private/);
});

test("performance preserves roster preview until full success or failure rather than completing at preview", async () => {
    for (const fail of [false,true]) {
        const {run,requests}=app();
        run(`let firePreview;globalThis.window={setTimeout:callback=>(firePreview=callback,1),clearTimeout:()=>{}};
            let perfTime=0;const collector=new AtlasPerformanceCollector(()=>perfTime,()=>{});
            performanceCollector=()=>collector;
            mountSquad=(data,status)=>{content.innerHTML=status;return (data,next)=>{content.innerHTML=next}};
            state.route="squad";collector.begin({route:"squad",careerId:1,snapshotId:113});`);
        const pending=run('renderSquad(()=>true)');
        run('perfTime=10;firePreview()');
        requests[1].resolve({players:[{ea_player_id:12}]});
        await pending;
        assert.equal(run('collector.runs[0].firstDataDomMs'),10);
        assert.equal(run('collector.runs[0].completeDomMs'),null);
        run('perfTime=40');
        if (fail) requests[0].reject(new Error('offline'));
        else requests[0].resolve({players:[{ea_player_id:12}],financial:{}});
        await new Promise(resolve=>setImmediate(resolve));
        assert.equal(run('collector.runs[0].completeDomMs'),40);
        assert.equal(run('collector.runs[0].outcome'),fail?'partial_error':'ready');
    }
});

test("performance API integration retains one network fetch, distinguishes caches and ignores writes", async () => {
    const {run, networkApi}=app();
    run(`let perfTime=0;const collector=new AtlasPerformanceCollector(()=>perfTime,()=>{});
        performanceCollector=()=>collector;
        const network=[];globalThis.fetch=(path,options)=>new Promise((resolve,reject)=>network.push({path,options,resolve,reject}));
        collector.begin({route:"squad",careerId:1,snapshotId:113});`);
    const first=networkApi('/api/snapshots/113/squad');
    const second=networkApi('/api/snapshots/113/squad');
    assert.equal(run('network.length'),1);
    run('perfTime=12;network[0].resolve({ok:true,status:200,headers:{get:()=>"25"},json:async()=>({value:0})})');
    assert.equal((await first).value,0);
    assert.equal((await second).value,0);
    assert.deepEqual(JSON.parse(run('JSON.stringify(collector.runs[0].requests.map(r=>r.source))')),['network','inflight']);
    assert.equal(run('collector.runs[0].requests[0].bytes'),25);
    const match=networkApi('/api/snapshots/113/matches/4');
    run('network[1].resolve({ok:true,status:200,headers:{get:()=>null},json:async()=>({score:0})})');
    await match;
    await networkApi('/api/snapshots/113/matches/4');
    assert.equal(run('network.length'),2);
    assert.equal(run('collector.runs[0].requests[3].source'),'memory');
    assert.equal(run('collector.runs[0].requests[2].bytes'),undefined);
    const post=networkApi('/api/snapshots/113/example',{method:'POST',body:'private'});
    run('network[2].resolve({ok:true,status:200,json:async()=>({ok:true})})');
    await post;
    assert.equal(run('collector.runs[0].requests.length'),4);
    assert.doesNotMatch(run('collector.export()'),/private/);
});

function comparisonFixture() {
    const coverage = {games:1,minutes:90,fixtures:[4],components:["goals_derived"],source:"matchstats",smallSample:true};
    const one = {...coverage,total:0,per90:0,denominator:null,reason:null,rateReason:null,rateCoverage:coverage};
    const empty = {...coverage,games:0,minutes:0,fixtures:[],smallSample:false};
    const other = {...empty,total:null,per90:null,reason:"missing_components",rateReason:"missing_components",rateCoverage:empty};
    const player = (id,name,detailGames)=>({player_ea_id:id,display_name:name,registered_position:"ST",overall:70,potential:80,
        appearances:[{fixture_id:4,date:"2026-04-01",home_team_name:"Club",away_team_name:"Rival"}],filteredAppearances:[],
        filteredSummary:{games:1,minutes:90,detailGames,detailMinutes:detailGames*90,medianRating:7,ratingStdDev:0},
        generalSummary:{games:2,minutes:120},unknownCounts:{position:0,utilization:1,opponentDivision:1},
        profile:{careerDate:"2026-04-13",finance:{},attributes:{},evolution:{observations:1}}});
    return {careerDate:"2026-04-13",month:"2026-04",fixtureCount:2,sharedFixtures:[4],sharedFilteredFixtures:[],
        players:[player(12,"A",1),player(14,"B",0)],
        metrics:[{metric:"goals_derived",group:"attack",kind:"count",values:[one,other],
            differences:{total:{absolute:null,relative:null},per90:{absolute:null,relative:null}}}]};
}

test("comparison keeps a recorded zero and a small sample visible when the other player has no data", () => {
    const {run} = app();
    const markup = run(`comparisonResults(${JSON.stringify(comparisonFixture())}, "EFL League One")`);
    assert.match(markup, /abril de 2026/);
    assert.match(markup, /EFL League One/);
    assert.match(markup, /Jogos com atuação dos dois <b>1<\/b>/);
    assert.match(markup, /Gols \/90<\/th><td>0,00/);
    assert.match(markup, /Amostra pequena/);
    assert.match(markup, /Sem registro/);
    assert.match(markup, /Resumo geral do período/);
    assert.match(markup, /Atuações filtradas/);
    assert.match(markup, /Cobertura completa e fontes/);
    assert.match(markup, /Sinal positivo não indica superioridade/);
});

test("comparison highlights precise MatchStats values and shows the career value only when it differs", () => {
    const {run} = app();
    const result = comparisonFixture();
    const first = result.players[0];
    first.filteredSummary.minutes = 91.25;
    first.filteredSummary.bestRating = 7.465;
    first.filteredAppearances = [{...first.appearances[0], minutes:91.25, minutesSource:"matchstats",
        historyMinutes:90, rating:7.465, ratingSource:"matchstats", historyRating:7.42}];
    const second = result.players[1];
    second.filteredAppearances = [{...second.appearances[0], minutes:90, minutesSource:"matchstats",
        historyMinutes:90, rating:6.345, ratingSource:"career", historyRating:6.345}];
    const markup = run(`comparisonResults(${JSON.stringify(result)}, "League")`);
    const playerAppearances = id => markup.split(`data-history-detail="comparison-${id}"`)[1].split("</details>")[0];
    assert.match(playerAppearances(12), /<strong>91,25<\/strong><small[^>]*>MatchStats<\/small>\s*<small[^>]*>Histórico da carreira · 90</);
    assert.match(playerAppearances(12), /<strong>7,465<\/strong><small[^>]*>MatchStats<\/small>\s*<small[^>]*>Histórico da carreira · 7,42</);
    assert.match(playerAppearances(14), /<strong>90<\/strong><small[^>]*>MatchStats<\/small>/);
    assert.match(playerAppearances(14), /<strong>6,345<\/strong><small[^>]*>Histórico da carreira<\/small>/);
    assert.doesNotMatch(playerAppearances(14), /Histórico da carreira · 90/);
    assert.match(markup, /Melhor nota<\/th><td>7,465<\/td>/);
});

test("comparison total mode keeps percentage point differences and localized labels", () => {
    const {run} = app();
    const result = comparisonFixture();
    result.metrics[0].kind="percent";
    result.metrics[0].metric="pass_accuracy";
    result.metrics[0].values[0].total=90;
    result.metrics[0].values[1].total=80;
    result.metrics[0].differences.total={absolute:10,relative:12.5};
    let markup = run(`comparisonResults(${JSON.stringify(result)}, "Liga", "total")`);
    assert.match(markup,/10,00 p.p./);
    assert.match(markup,/12,50 %/);
    assert.doesNotMatch(markup,/Precisão geral de passe \/90/);
    run('state.status = {settings:{language:"en-GB"}}');
    markup = run(`comparisonResults(${JSON.stringify(result)}, "League", "total")`);
    assert.match(markup,/Overall pass accuracy/);
    assert.match(markup,/Whole-period summary/);
    run('state.status = {settings:{language:"es-ES"}}');
    assert.match(run(`comparisonResults(${JSON.stringify(result)}, "Liga", "total")`),/Precisión general de pase/);
});

test("comparison condenses default coverage and retains detailed per-metric fixture links", () => {
    const {run} = app();
    const markup = run(`comparisonResults(${JSON.stringify(comparisonFixture())}, "Liga")`);
    const attack=markup.split('data-history-detail="comparison-group-attack"')[1].split('</details>')[0];
    assert.doesNotMatch(attack, /1 jogos · 90 min/);
    assert.match(markup,/MatchStats · 1 jogos · 90 min/);
    assert.match(markup,/data-match="4"/);
});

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
    const networkApi = run('api');
    run(`api = read; bindContent = () => {}; applyIcons = () => {};
        Object.assign(state, {careerId: 1, snapshotId: 113, careers: [{id: 1}],
            snapshots: [{id: 113, season_index: 0}, {id: 119, season_index: 0}]});`);
    return {page, requests, run, networkApi};
}

function chronologyDom(page, events) {
    const harness={mounts:0,active:null,cards:[],groups:[],controls:{},html:""};
    Object.defineProperty(page,'innerHTML',{get(){return harness.html},set(html){
        harness.mounts++;harness.html=html;harness.active=null;
        const query={value:(html.match(/id="chronologyQuery"[^>]*value="([^"<>]*)"/)||[])[1]||'',selectionStart:0,selectionEnd:0,
            focus(){harness.active=this}};
        const type={value:(html.match(/<option value="([^"<>]*)" selected/)||[])[1]||'all'};
        harness.controls={'#chronologyQuery':query,'#chronologyType':type,'[data-chronology-visible]':{textContent:''},
            '[data-chronology-events]':{hidden:/data-chronology-events hidden/.test(html)},'[data-chronology-empty]':{hidden:/data-chronology-empty hidden/.test(html)}};
        const months=new Map();
        harness.cards=events.map((event,index)=>{
            const tag=(html.match(new RegExp('<article[^>]*data-chronology-event="'+index+'"[^>]*>'))||[])[0]||'';
            const card={dataset:{chronologyEvent:String(index)},hidden:/\bhidden(?:\s|>)/.test(tag),link:{dataset:{match:String(event.fixture_id||'')},closest(){return null},onclick(){},focus(){harness.active=this;this.focused=true}}};
            const key=/^\d{4}-\d{2}-\d{2}$/.test(event.date||'')?event.date.slice(0,7):'no-date';
            if(!months.has(key))months.set(key,[]);months.get(key).push(card);return card;
        });
        harness.groups=[...months.values()].map(cards=>({hidden:cards.every(card=>card.hidden),count:{textContent:''},
            querySelector(){return this.count},querySelectorAll(selector){return selector.includes(':not')?cards.filter(card=>!card.hidden):cards}}));
    },configurable:true});
    page.querySelector=selector=>harness.controls[selector]||null;
    page.querySelectorAll=selector=>selector==='[data-chronology-event]'?harness.cards:selector==='[data-chronology-month]'?harness.groups:selector.startsWith('[data-match=')?harness.cards.map(card=>card.link).filter(link=>selector===`[data-match="${link.dataset.match}"]`):[];
    return harness;
}

test('UX-01 chronology typing preserves its controls and selection without another fetch',async()=>{
    const {run,page,requests}=app();
    const events=[{type:'match',date:'2025-03-01',title:'Vitória de Álvaro',description:'Recorded',precision:'exact'},
        {type:'loan',date:'2025-03-02',title:'Empréstimo',description:'Álvaro',precision:'exact'},
        {type:'contract',date:'2025-04-01',title:'Contrato de João',description:'Recorded',precision:'exact'}];
    const dom=chronologyDom(page,events);
    run('state.route="chronology";state.status={settings:{language:"pt-BR"}}');
    const task=run('renderChronology(()=>true)');requests[0].resolve({summary:{event_count:3,exact:3,by_type:{match:1,loan:1,contract:1}},events});await task;
    const q=dom.controls['#chronologyQuery'],type=dom.controls['#chronologyType'],link=dom.cards[0].link.onclick;
    q.focus();q.selectionStart=q.selectionEnd=3;
    for(const value of ['a','al','alvaro']){q.value=value;q.oninput();}
    assert.equal(requests.length,1);assert.equal(dom.mounts,1);assert.equal(dom.active,q);
    assert.equal(q.selectionStart,3);assert.equal(dom.cards[0].link.onclick,link);
    assert.deepEqual(dom.cards.map(card=>card.hidden),[false,false,true]);
    assert.equal(dom.groups[1].hidden,true);assert.match(dom.controls['[data-chronology-visible]'].textContent,/2/);
    type.value='match';type.onchange();assert.deepEqual(dom.cards.map(card=>card.hidden),[false,true,true]);
    q.value='absent';q.oninput();assert.ok(dom.cards.every(card=>card.hidden));assert.equal(dom.controls['[data-chronology-empty]'].hidden,false);
    q.value='';type.value='all';q.oninput();assert.ok(dom.cards.every(card=>!card.hidden));
    assert.equal(dom.controls['[data-chronology-empty]'].hidden,true);assert.equal(dom.controls['[data-chronology-events]'].hidden,false);
    assert.equal(requests.length,1);assert.equal(dom.mounts,1);assert.equal(run('state.snapshotId'),113);
});

test('UX-01 chronology keeps a selected event type visible when the selected cutoff has zero such events',async()=>{
    const {run,page,requests}=app(),events=[{type:'snapshot',date:'2025-03-01',title:'Capture',precision:'snapshot'}];
    const dom=chronologyDom(page,events);
    run('state.status={settings:{language:"pt-BR"}};state.chronologyType="loan"');
    const task=run('renderChronology(()=>true)');requests[0].resolve({summary:{event_count:1,snapshot_based:1,by_type:{snapshot:1}},events});await task;
    assert.match(page.innerHTML,/<option value="loan" selected>Empréstimo \(0\)<\/option>/);
    assert.equal(dom.controls['#chronologyType'].value,'loan');assert.equal(dom.cards[0].hidden,true);
    dom.controls['#chronologyQuery'].value='';dom.controls['#chronologyQuery'].oninput();
    assert.equal(run('state.chronologyType'),'loan');assert.equal(dom.controls['[data-chronology-empty]'].hidden,false);
    assert.equal(requests.length,1);assert.equal(run('state.snapshotId'),113);
});

test('UX-01 chronology filters from a superseded view cannot change another view',async()=>{
    const {run,page,requests}=app(),events=[{type:'match',date:'2025-03-01',title:'Original',precision:'exact'}];
    const dom=chronologyDom(page,events);let current=true;
    const task=run('renderChronology')( ()=>current );
    requests[0].resolve({summary:{event_count:1,exact:1,by_type:{match:1}},events});await task;
    current=false;const q=dom.controls['#chronologyQuery'];q.value='stale';q.oninput();
    assert.equal(run('state.chronologyQuery'),'');assert.equal(requests.length,1);assert.equal(dom.mounts,1);assert.equal(dom.cards[0].hidden,false);
});

test('UX-01 back and forward recover each chronology query, type, cutoff and point of return',async()=>{
    const {run,page,requests}=app();
    const events=[{type:'match',date:'2025-03-01',title:'Álvaro',precision:'exact',fixture_id:9},
        {type:'contract',date:'2025-04-01',title:'João',precision:'exact'}];
    const payload={summary:{event_count:2,exact:2,by_type:{match:1,contract:1}},events};
    const dom=chronologyDom(page,events),settle=()=>new Promise(resolve=>setImmediate(resolve));
    run(`const CSS={escape:value=>value};closeSearch=setActiveNav=renderBreadcrumbs=updateSystemUi=()=>{};
        renderMatch=async()=>{};state.status={settings:{language:"pt-BR"}};navigate("chronology")`);
    requests[0].resolve(payload);await settle();
    dom.controls['#chronologyQuery'].value='alvaro';dom.controls['#chronologyQuery'].oninput();
    dom.controls['#chronologyType'].value='match';dom.controls['#chronologyType'].onchange();page.scrollTop=420;
    run('navigate')( 'match',{id:9},true,dom.cards[0].link );await settle();
    run('selectSnapshot(119)');await settle();run('navigate("chronology")');
    requests[1].resolve(payload);await settle();
    dom.controls['#chronologyQuery'].value='joao';dom.controls['#chronologyQuery'].oninput();
    dom.controls['#chronologyType'].value='contract';dom.controls['#chronologyType'].onchange();page.scrollTop=73;
    run('goHistory(-2)');requests[2].resolve(payload);await settle();
    assert.equal(run('state.snapshotId'),113);assert.equal(run('state.chronologyQuery'),'alvaro');assert.equal(run('state.chronologyType'),'match');
    assert.equal(dom.controls['#chronologyQuery'].value,'alvaro');assert.equal(dom.controls['#chronologyType'].value,'match');
    assert.deepEqual(dom.cards.map(card=>card.hidden),[false,true]);assert.equal(page.scrollTop,420);assert.equal(dom.cards[0].link.focused,true);
    run('goHistory(2)');requests[3].resolve(payload);await settle();
    assert.equal(run('state.snapshotId'),119);assert.equal(run('state.chronologyQuery'),'joao');assert.equal(run('state.chronologyType'),'contract');
    assert.deepEqual(dom.cards.map(card=>card.hidden),[true,false]);assert.equal(page.scrollTop,73);
    run('delete state.history[0].chronologyFilters;goHistory(-2)');requests[4].resolve(payload);await settle();
    assert.equal(run('state.chronologyQuery'),'');assert.equal(run('state.chronologyType'),'all');
    assert.deepEqual(requests.map(request=>request.path),[113,119,113,119,113].map(id=>`/api/careers/1/chronology?snapshot_id=${id}`));
});

test('UX-02 operational instants show local time while career dates keep their calendar day', () => {
    const originalZone = process.env.TZ;
    try {
        for (const [zone, date, time] of [
            ['America/Sao_Paulo', '31/12/2025', '21:30:00'],
            ['Pacific/Kiritimati', '01/01/2026', '14:30:00'],
            ['UTC', '01/01/2026', '00:30:00'],
        ]) {
            process.env.TZ = zone;
            const {run} = app();run('state.status={settings:{language:"pt-BR"}}');
            const displayed = run('dateTimeText("2026-01-01T00:30:00Z")');
            assert.ok(displayed.includes(date), displayed);
            assert.ok(displayed.includes(time), displayed);
            assert.match(displayed, /(?:GMT|UTC|BRT)/);
            assert.equal(run('dateText("2026-01-01")'), '01/01/2026');
            assert.equal(run('timestampDate("2026-01-01T02:30:00.123456+02:00").getTime()'), Date.UTC(2026,0,1,0,30,0,123));
            const cell = run('dateTimeCell("1970-01-01T00:00:00Z")');
            assert.match(cell, /data-sort="0"/);
            assert.match(cell, /datetime="1970-01-01T00:00:00Z" title="1970-01-01T00:00:00Z"/);
            const earlier = run('timestampDate("2025-12-31T23:59:00Z").getTime()');
            const later = run('timestampDate("2026-01-01T00:00:00Z").getTime()');
            assert.ok(earlier < later);
            assert.equal(run(`parseSortValue({dataset:{sort:"${earlier}"},textContent:"31/12/2025"}).value`),earlier);
        }
    } finally {
        if (originalZone === undefined) delete process.env.TZ; else process.env.TZ = originalZone;
    }
});

test('UX-02 timestamps preserve unknown precision, invalid calendar values and escaped source text', () => {
    const {run} = app();
    for (const raw of ['2027','2026-01-01','2026-01-01T00:30:00','2025-02-29T00:00:00Z',
        '2026-02-30T00:00:00Z','2026-01-01T24:00:00Z','2026-01-01T00:00:00+99:00']) {
        assert.equal(run(`timestampDate(${JSON.stringify(raw)})`),null);
        assert.equal(run(`dateTimeText(${JSON.stringify(raw)})`),raw);
        assert.doesNotMatch(run(`dateTimeCell(${JSON.stringify(raw)})`), /data-sort|<time/);
    }
    assert.equal(run('timestampDate("2024-02-29T00:00:00Z").getUTCDate()'),29);
    assert.equal(run('dateTimeText(null)'),'–');
    assert.equal(run('dateTimeText("")'),'–');
    const malicious=run('dateTimeCell(\'<img src=x onerror="bad()">\')');
    assert.match(malicious,/&lt;img/);assert.doesNotMatch(malicious,/<img/);
});

for (const [language, title, events, pending, sourceScope] of [
    ['pt-BR','Registro de importações','Eventos de snapshots e importação','Exports sem vínculo','não são limitados ao snapshot'],
    ['en-GB','Import log','Snapshot and importer events','Unlinked exports','not limited to the selected snapshot'],
    ['es-ES','Registro de importaciones','Eventos de snapshots e importación','Exports sin vínculo','no se limitan al snapshot'],
]) {
    test(`UX-02 Import log uses ${language}, preserves source values and never changes the selected cutoff`, async () => {
        const {run,page,requests}=app();
        run(`state.status={settings:{language:${JSON.stringify(language)}},matchStats:{exports:3,linked:2,pending:1,roots:["<root>"]}};
            state.snapshots=[{id:113,career_date:"2025-12-31",import_sequence:1}];content.querySelector=()=>null;`);
        const task=run('renderImports(()=>true)');
        assert.deepEqual(requests.map(r=>r.path),['/api/imports','/api/careers/1/clock']);
        requests[0].resolve([{occurred_at:'2026-01-01T00:30:00Z',level:'info',code:'source_code',message:'<source message>',snapshot_external_id:'raw-id'}]);
        requests[1].resolve({careerDate:'2026-01-01',snapshotDate:'2025-12-31',source:'transfer_pulse',pulseCount:1,
            recentPulses:[{career_date:'2026-01-01',player_count:0,loan_count:null,imported_at:'2026-01-01T00:30:00Z',public_id:'<pulse>'}]});
        await task;
        for (const label of [title,events,pending,sourceScope,'source_code','raw-id','&lt;source message&gt;','&lt;root&gt;','&lt;pulse&gt;']) assert.ok(page.innerHTML.includes(label),label);
        assert.match(page.innerHTML,/datetime="2026-01-01T00:30:00Z" title="2026-01-01T00:30:00Z"/);
        assert.match(page.innerHTML,/<td class="num">0<\/td><td class="num">–<\/td>/);
        assert.match(page.innerHTML, /data-action="scan"/);
        assert.doesNotMatch(page.innerHTML, /data-reset-(target|delete-files|career)/);
        assert.equal(run('state.snapshotId'),113);assert.equal(run('state.careerId'),1);
        assert.equal(run('state.careerClock.source'),'transfer_pulse');
        assert.equal(requests.length,2);
    });
}

for (const [language,title,month,observed,sourceLabel,matchLabel] of [
    ['pt-BR','Linha do tempo da carreira','dezembro de 2025','Observado entre snapshots','Comparação entre snapshots','Abrir partida'],
    ['en-GB','Career timeline','December 2025','Observed between snapshots','Snapshot comparison','Open match'],
    ['es-ES','Cronología de la carrera','diciembre de 2025','Observado entre snapshots','Comparación entre snapshots','Abrir partido'],
]) {
    test(`UX-02 chronology localizes dates and provenance without rewriting events (${language})`,async()=>{
        const {run,page,requests}=app();
        run(`state.status={settings:{language:${JSON.stringify(language)}}}`);
        const payload={summary:{event_count:2,exact:1,snapshot_based:1,estimated:0,by_type:{squad:1,match:1}},events:[
            {type:'squad',date:'2025-12-31',precision:'snapshot',source:'snapshot comparison',title:'<Source title>',description:'<original>',player_id:8},
            {type:'match',date:'2025-12-30',precision:'exact',source:'fixtures.csv',title:'Original match',description:'1:0',fixture_id:9},
        ]};
        run('content.querySelector=()=>({})');
        const before=JSON.stringify(payload),task=run('renderChronology(()=>true)');
        assert.equal(requests[0].path,'/api/careers/1/chronology?snapshot_id=113');
        requests[0].resolve(payload);await task;
        for(const label of [title,month,observed,sourceLabel,matchLabel,'&lt;Source title&gt;','&lt;original&gt;','fixtures.csv']) assert.ok(page.innerHTML.includes(label),label);
        assert.match(page.innerHTML,/title="snapshot comparison"/);
        assert.match(page.innerHTML,/<time datetime="2025-12-31">/);
        assert.match(page.innerHTML,/data-player="8"/);assert.match(page.innerHTML,/data-match="9"/);
        assert.match(page.innerHTML,/aria-label=/);
        assert.equal(JSON.stringify(payload),before);assert.equal(requests.length,1);
        assert.equal(run('state.snapshotId'),113);assert.equal(run('state.careerId'),1);
    });
}

test('UX-02 chronology does not turn absent or invalid precision, dates and sources into exact evidence',()=>{
    const {run}=app();run('state.status={settings:{language:"pt-BR"}}');
    for(const precision of [undefined,null,'future','<unknown>']) {
        const markup=run(`chronologyPrecisionMarkup(${JSON.stringify({date:'2025-12-31',precision})})`);
        assert.match(markup,/Precisão indisponível/);assert.doesNotMatch(markup,/good|Data registrada na fonte/);
    }
    for(const date of [undefined,null,'','2025-02-29','2025-13-01','2025-12-31T00:00:00Z','<img src=x onerror="bad()">']) {
        const markup=run(`chronologyDateMarkup(${JSON.stringify(date)??'undefined'})`);
        assert.match(markup,/Data indisponível/);assert.doesNotMatch(markup,/<time|<img/);
        assert.doesNotMatch(run(`chronologyPrecisionMarkup(${JSON.stringify({date,precision:'exact'})})`),/good/);
    }
    assert.match(run('chronologyDateMarkup("2024-02-29")'),/datetime="2024-02-29"/);
    assert.match(run('chronologySourceMarkup(null)'),/Fonte indisponível/);
    assert.match(run(`chronologySourceMarkup("<img src=x>")`),/&lt;img src=x&gt;/);
    assert.doesNotMatch(run(`chronologySourceMarkup("<img src=x>")`),/<img/);
    assert.match(run('chronologyPrecisionMarkup({date:"2025-12-31",precision:"estimated"})'),/Data estimada/);
    assert.match(run('chronologyPrecisionMarkup({date:"2025-12-31",precision:"manual"})'),/Registro manual/);
});

test('UX-02 chronology career dates retain their day across browser time zones',()=>{
    const originalZone=process.env.TZ;
    try {
        for(const zone of ['America/Sao_Paulo','UTC','Pacific/Kiritimati']) {
            process.env.TZ=zone;const {run}=app();run('state.status={settings:{language:"pt-BR"}}');
            assert.match(run('chronologyDateMarkup("2025-12-31")'),/>31\/12\/2025<\/time>/);
        }
    } finally {
        if(originalZone===undefined) delete process.env.TZ;else process.env.TZ=originalZone;
    }
});

for(const [language,words] of [
    ['pt-BR',['Snapshot capturado','Vitória contra <Rival>','Contrato: <Nome>','Fim do empréstimo de entrada','Jogador da base registrado','Premiação registrada','Entrada no elenco','Saída do elenco','Evolução','Maior vitória no recorte capturado','Maior nota por partida no recorte capturado']],
    ['en-GB',['Snapshot captured','Win against <Rival>','Contract: <Nome>','Incoming loan ends','Academy player recorded','Award recorded','Joined the squad','Left the squad','Development','Biggest win in the captured data','Best match rating in the captured data']],
    ['es-ES',['Snapshot capturado','Victoria contra <Rival>','Contrato: <Nome>','Fin de la cesión de entrada','Jugador de cantera registrado','Premio registrado','Entrada en la plantilla','Salida de la plantilla','Evolución','Mayor victoria en los datos capturados','Mejor nota por partido en los datos capturados']],
]) {
    test(`UX-02 timeline event text uses source values and localized templates (${language})`,()=>{
        const {run}=app();run(`state.status={settings:{language:${JSON.stringify(language)}}}`);
        const values={player:'<Nome>',opponent:'<Rival>',competition:'<Liga>',snapshot:'id-original',season:2,goalsFor:2,goalsAgainst:0,
            incoming:true,club:'<Clube>',months:0,wage:0,role:3,overall:0,potential:null,position:'CB',awardType:0,count:2,before:0,after:2,rating:9.5};
        const keys=['snapshot','match','contract','loan_end','youth','award','squad_arrival','squad_departure','development','biggest_win','best_rating'];
        for(const [i,key] of keys.entries()) {
            const event={title:'Legacy title',description:'Legacy description',presentation:{key,values}},before=JSON.stringify(event);
            const text=run(`chronologyEventText(${JSON.stringify(event)})`);
            assert.ok(text.title.includes(words[i]),key);assert.doesNotMatch(text.description,/undefined|NaN|null|Legacy description/);
            assert.equal(JSON.stringify(event),before);
            if(key==='contract') {assert.match(text.description,/0 .* · 0 € /);assert.match(text.description,/Rot/);}
            if(key==='youth'||key==='squad_arrival') assert.match(text.description,/OVR 0 · POT –/);
            if(key==='development') assert.equal(text.description,'OVR 0 → 2');
            if(key==='match') assert.equal(text.description,'<Liga> · 2:0');
        }
    });
}

test('UX-02 timeline text preserves legacy/unknown formats and never infers a result from partial scores',()=>{
    const {run}=app();run('state.status={settings:{language:"pt-BR"}}');
    for(const presentation of [undefined,null,{key:'future',values:{}},{key:'match'},{key:'match',values:[]},{key:'loan_end',values:{incoming:null}}]) {
        const text=run(`chronologyEventText(${JSON.stringify({title:'Original <nome>',description:'Original description',presentation})})`);
        assert.equal(text.title,'Original <nome>');assert.equal(text.description,'Original description');
    }
    for(const goalsAgainst of [null,undefined,'bad']) {
        const text=run(`chronologyEventText(${JSON.stringify({presentation:{key:'match',values:{opponent:'Rival',goalsFor:0,goalsAgainst}}})})`);
        assert.equal(text.title,'Partida contra Rival');
    }
    for(const [score,word] of [[[0,0],'Empate'],[[0,1],'Derrota']]) {
        const text=run(`chronologyEventText(${JSON.stringify({presentation:{key:'match',values:{opponent:'Rival',goalsFor:score[0],goalsAgainst:score[1]}}})})`);
        assert.ok(text.title.startsWith(word));
    }
    const missing=run('chronologyEventText({presentation:{key:"contract",values:{player:"P",wage:null,months:null,role:null}}})');
    assert.match(missing.description,/Não registrado · – meses · – por semana/);assert.doesNotMatch(missing.description,/0 €|0 meses/);
    for(const [role,label] of [['-1','a definir'],['0','a definir'],['3','Rotação'],['3.5','Papel desconhecido (3.5)']]) {
        const text=run(`chronologyEventText(${JSON.stringify({presentation:{key:'contract',values:{role}}})})`);
        assert.ok(text.description.startsWith(label));
    }
});

test('UX-02 timeline searches localized event text, escapes captured names and preserves source data',async()=>{
    const {run,page,requests}=app();
    run('state.status={settings:{language:"pt-BR"}};state.chronologyQuery="vitória";content.querySelector=()=>({})');
    const payload={summary:{event_count:1,exact:1,snapshot_based:0,estimated:0,by_type:{match:1}},events:[
        {type:'match',date:'2025-03-31',precision:'exact',source:'fixtures.csv',title:'Sieg gegen Rival',description:'Legacy',fixture_id:5,
            presentation:{key:'match',values:{opponent:'<img src=x>',competition:'<Liga>',goalsFor:2,goalsAgainst:0}}},
    ]};
    const before=JSON.stringify(payload),task=run('renderChronology(()=>true)');requests[0].resolve(payload);await task;
    assert.match(page.innerHTML,/Vitória contra &lt;img src=x&gt;/);assert.match(page.innerHTML,/&lt;Liga&gt; · 2:0/);
    assert.doesNotMatch(page.innerHTML,/<img src=x>|Sieg gegen|<p>Legacy<\/p>/);assert.match(page.innerHTML,/data-match="5"/);
    assert.equal(JSON.stringify(payload),before);assert.equal(run('state.snapshotId'),113);assert.equal(requests.length,1);
});

test('UX-02 chronology exposes unknown date counts only when reported and keeps legacy summaries neutral',async()=>{
    for(const [language,hint] of [['pt-BR','sem data do evento comprovada'],['en-GB','event date unavailable'],['es-ES','sin fecha del evento comprobada']]) {
        for(const count of [undefined,0,1]) {
            const {run,page,requests}=app();
            run(`state.status={settings:{language:${JSON.stringify(language)}}};content.querySelector=()=>({})`);
            const task=run('renderChronology(()=>true)');
            requests[0].resolve({summary:{event_count:1,exact:count===0?1:0,snapshot_based:0,estimated:0,unknown:count,by_type:{loan:1}},
                events:[{type:'loan',title:'Loan',date:count===0?'2025-03-31':null,precision:count===0?'exact':'unknown',source:'loans.csv'}]});
            await task;
            assert.equal(page.innerHTML.includes(hint),count===1);
            assert.doesNotMatch(page.innerHTML,/undefined|NaN/);
            assert.equal(requests.length,1);assert.equal(run('state.snapshotId'),113);
        }
    }
});

test('UX-02 chronology groups unknown dates safely and retains filter selection and stale-view protection',async()=>{
    const {run,page,requests}=app();
    run('state.status={settings:{language:"pt-BR"}};state.chronologyType="match";state.chronologyQuery="partida"');
    const payload={summary:{event_count:2,exact:0,snapshot_based:0,estimated:0,by_type:{match:1,contract:1}},events:[
        {type:'match',date:'not-a-date',source:null,title:'Unknown day',description:'Original'},
        {type:'contract',date:'2025-12-31',precision:'exact',title:'Filtered contract'},
    ]};
    const dom=chronologyDom(page,payload.events);
    let task=run('renderChronology(()=>true)');requests[0].resolve(payload);await task;
    assert.match(page.innerHTML,/<h2>Data indisponível<\/h2>/);
    assert.match(page.innerHTML,/value="match" selected/);assert.match(page.innerHTML,/value="partida"/);
    assert.match(page.innerHTML,/Unknown day/);assert.equal(dom.cards[1].hidden,true);assert.equal(dom.cards[0].hidden,false);
    assert.equal(run('state.chronologyType'),'match');assert.equal(run('state.chronologyQuery'),'partida');
    task=run('renderChronology(()=>false)');page.innerHTML='Newer view';requests[1].resolve(payload);await task;
    assert.equal(page.innerHTML,'Newer view');assert.equal(requests.length,2);assert.equal(run('state.snapshotId'),113);
});

test('UX-02 import counts distinguish unavailable data from recorded zero', async () => {
    for (const known of [false,true]) {
        const {run,page,requests}=app();
        run(`state.status={settings:{language:"pt-BR"},matchStats:${known?'{exports:0,linked:0,pending:0}':'{}'}};content.querySelector=()=>null;`);
        const task=run('renderImports(()=>true)');requests[0].resolve([]);
        requests[1].resolve(known?{source:'snapshot',careerDate:'2026-01-01',pulseCount:0,recentPulses:[]}:null);
        await task;
        const metrics=page.innerHTML.split('<div class="grid metrics">')[1].split('<section class="card pad">')[0];
        if (known) {
            assert.match(metrics,/>0<\/strong>/);assert.match(metrics,/Nenhuma partida detalhada sem vínculo/);
            assert.match(page.innerHTML,/Nenhum pulso diário\/de movimentação foi importado/);
        } else {
            assert.doesNotMatch(metrics,/>0<\/strong>/);assert.match(metrics,/Informação indisponível/);
            assert.doesNotMatch(page.innerHTML,/Nenhuma partida detalhada sem vínculo|Nenhum pulso diário\/de movimentação foi importado/);
        }
    }
});

test('UX-01 late import responses do not replace a newer view or its career clock', async () => {
    const {run,page,requests}=app();
    run('state.careerClock={careerDate:"old"};content.querySelector=()=>null');
    const task=run('renderImports(()=>false)');page.innerHTML='new view';
    requests[0].resolve([]);requests[1].resolve({careerDate:'late',source:'snapshot'});await task;
    assert.equal(page.innerHTML,'new view');assert.equal(run('state.careerClock.careerDate'),'old');
    assert.equal(run('state.snapshotId'),113);
});

for (const [language,evidence,coverage] of [
    ['pt-BR','Jogos da sequência','partidas com placar e vínculo verificáveis'],
    ['en-GB','Streak matches','matches with verified scores and club links'],
    ['es-ES','Partidos de la racha','partidos con marcador y vínculo verificables'],
]) {
    test(`FUT-04 record evidence retains each observed fixture and score coverage (${language})`,()=>{
        const {run}=app();run(`state.status={settings:{language:${JSON.stringify(language)}}}`);
        const catalog={periodLabel:'Season',scoreCoverage:{observedFixtures:4,eligibleScoreFixtures:3,excludedFixtures:1,undatedFixtures:0},
            matchRecords:[{label:'Biggest win',fixture_id:8,observation_snapshot_id:20,opponent:'Rival',value:'4:0',value_type:'text'}],
            streakRecords:[{label:'Longest winning streak',value:2,start_date:'2025-08-03',end_date:'2025-08-04',
                fixtures:[{fixture_id:3,observation_snapshot_id:30,date:'2025-08-03',opponent:'<Rival>',score:'1:0',competition_name:'League'},
                          {fixture_id:4,observation_snapshot_id:40,date:'2025-08-04',opponent:'Away',score:'2:0',competition_name:'Cup'}]}]};
        const markup=run(`recordCatalog(${JSON.stringify(catalog)})`);
        assert.ok(markup.includes(evidence));assert.ok(markup.includes(coverage));
        assert.match(markup,/3 \/ 4/);
        assert.match(markup,/data-match="8" data-observation-snapshot="20"/);
        assert.match(markup,/data-match="3" data-observation-snapshot="30"/);
        assert.match(markup,/data-match="4" data-observation-snapshot="40"/);
        assert.match(markup,/&lt;Rival&gt; · 1:0/);
        assert.match(markup,/<details data-history-detail="record-streak-0">/);
        delete catalog.scoreCoverage;delete catalog.streakRecords[0].fixtures;
        const legacy=run(`recordCatalog(${JSON.stringify(catalog)})`);
        assert.doesNotMatch(legacy,/record-streak-0|undefined|NaN|0 \/ 0/);
    });
}

for (const [language,boundary] of Object.entries({
    'pt-BR':'Histórico profissional capturado; não confirma a estreia absoluta nem partidas da base.',
    'en-GB':'Captured professional history; this does not confirm the absolute debut or academy matches.',
    'es-ES':'Historial profesional capturado; no confirma el debut absoluto ni partidos de la cantera.',
})) {
    test(`FUT-03 youth trajectory keeps captured minutes and match links separate from academy data (${language})`,async()=>{
        const {run,page,requests}=app();
        run(`state.status={settings:{language:${JSON.stringify(language)}}}`);
        const fixture={snapshot:{id:113,career_date:'2025-09-01'},summary:{count:2,average_overall:60,average_potential:84},
            players:[{player_ea_id:101,display_name:'<Prospect>',overall:63,potential:84,primary_position:'CM',
                academyCheckpoints:[{career_date:'2025-09-01',overall:63,potential:84},
                                    {career_date:'2025-08-01',overall:60,potential:84}],
                firstProfessionalAppearance:{fixture_id:20,date:'2025-08-20',minutes_played:17,
                    home_team_name:'Home',away_team_name:'Away'}},
                {player_ea_id:102,display_name:'First observation',overall:60,potential:80,primary_position:'GK',
                 academyCheckpoints:[{career_date:'2025-09-01',overall:60,potential:80}]}]};
        const rendered=run('renderYouth(()=>true)');
        assert.equal(requests[0].path,'/api/snapshots/113/youth');
        requests[0].resolve(fixture);await rendered;
        assert.match(page.innerHTML,/17 min/);
        assert.ok(page.innerHTML.includes(boundary));
        assert.match(page.innerHTML,/data-match="20"/);
        assert.match(page.innerHTML,/data-mode="youth_development"/);
        assert.match(page.innerHTML,/&lt;Prospect&gt;/);
        assert.doesNotMatch(page.innerHTML,/0 min|\+0/);
        const first=page.innerHTML.split('youth-development-102')[1].split('</details>')[0];
        assert.doesNotMatch(first,/ min|data-match/);
    });
}

test("comparison separates current attributes from growth references in all languages", () => {
    const report=comparisonFixture();
    report.players.forEach((p,i)=>Object.assign(p.profile,{
        snapshotId:119,attributes:{shooting:{finishing:66+i,shot_power:0,volleys:null}},
        growthAttributes:{shooting:{finishing:42+i,shot_power:0,volleys:null}},
        attributeProvenance:{current:{source:"player_states.raw_json",snapshotId:119,careerDate:"2026-04-13"},
            growth:{source:"player_growth_states.raw_json",recordedSnapshotId:119,recordedCareerDate:"2026-04-13",baselineDate:null}},
    }));
    const messages={"pt-BR":"Data-base não informada","en-GB":"Baseline date not recorded","es-ES":"Fecha de referencia no registrada"};
    for (const [language,message] of Object.entries(messages)) {
        const {run}=app();run(`state.status={settings:{language:${JSON.stringify(language)}}}`);
        const markup=run(`comparisonResults(${JSON.stringify(report)},"League")`);
        const attributes=markup.split('data-history-detail="comparison-attributes"')[1];
        const current=attributes.split('data-history-detail="comparison-growth-attributes"')[0];
        const growth=attributes.split('data-history-detail="comparison-growth-attributes"')[1].split('</details>')[0];
        assert.match(current,/<td>66<\/td><td>67<\/td>/);
        assert.match(current,/<td>0<\/td><td>0<\/td>/);
        assert.match(current,/<td>–<\/td><td>–<\/td>/);
        assert.doesNotMatch(current,/<td>42<\/td>/);
        assert.match(growth,/<td>42<\/td><td>43<\/td>/);
        assert.match(growth,/<td>0<\/td><td>0<\/td>/);
        assert.ok(growth.includes(message));
        assert.doesNotMatch(growth,/player_growth_states/);
    }
});

test("comparison does not label attributes without matching provenance as current", () => {
    const report=comparisonFixture(), {run}=app();
    report.players.forEach(p=>Object.assign(p.profile,{
        snapshotId:119,attributes:{shooting:{finishing:42}},growthAttributes:null,
        attributeProvenance:{current:{source:"player_states.raw_json",snapshotId:120},growth:null},
    }));
    const markup=run(`comparisonResults(${JSON.stringify(report)},"League")`);
    const attributes=markup.split('data-history-detail="comparison-attributes"')[1].split('</details>')[0];
    assert.match(attributes,/Origem dos atributos não confirmada/);
    assert.match(attributes,/<td>–<\/td><td>–<\/td>/);
    assert.doesNotMatch(attributes,/<td>42<\/td>/);
    assert.doesNotMatch(markup,/comparison-growth-attributes/);
    report.players.forEach(p=>delete p.profile.attributeProvenance);
    assert.doesNotMatch(run(`comparisonResults(${JSON.stringify(report)},"League")`).split('data-history-detail="comparison-attributes"')[1].split('</details>')[0],/<td>42<\/td>/);
});

function attributeFixture() {
    const change = {initial:{snapshotId:1,date:"2025-07-01"},current:{snapshotId:119,date:"2026-03-29"},
        values:{overall:{initial:60,current:64,delta:4},potential:{initial:80,current:80,delta:0},finishing:{initial:0,current:0,delta:0}},
        increased:0,decreased:0,comparableAttributes:1};
    const labels = {title:["Evolução de atributos","Attribute development","Evolución de atributos"],
        overall:["GER","OVR","GRL"],potential:["Potencial","Potential","Potencial"],
        wage:["Salário semanal importado","Imported weekly wage","Salario semanal importado"],
        annualWage:["Equivalente anual (semanal × 52)","Annual equivalent (weekly × 52)","Equivalente anual (semanal × 52)"],
        noContract:["Contrato não registrado neste corte","Contract not recorded at this cutoff","Contrato no registrado en este corte"],
        yearOnly:["Somente ano registrado","Only the year is recorded","Solo se registra el año"],
        roleNote:["Papel sem promessa de minutagem","Role without playing-time promise","Rol sin promesa de minutos"]};
    return {snapshotId:119,snapshotCareerDate:"2026-03-29",teamName:"Club",scope:"professional",playerCount:1,
        availableMonths:["2025-07","2026-03"],period:{startMonth:"2025-07",endMonth:"2026-03"},
        groups:{technique:["finishing"]},labels,
        players:[{playerEaId:7,name:"Álvaro",position:"ST",age:21,status:"professional",currentRecorded:true,
            lastObserved:change.current,partialSeason:false,includesBeforeClub:false,comparison:change,
            months:[{month:"2026-03",state:"recorded",partial:false,comparison:change}],
            contract:{state:"recorded",snapshotId:119,date:"2026-03-29",teamEaId:10,teamName:"Club",weeklyWage:0,
                annualWage:0,signedDate:"2025-07-01",durationMonths:36,expires:"2028",role:null,signingBonus:null,
                remaining:{precision:"year",years:2,expired:false},loans:[]},market:null}]};
}

function attributeUI() {
    const harness = app();
    const search={value:"",oninput:null}, download={disabled:false,isConnected:true}, scope={value:"professional"};
    const card={dataset:{attributePlayer:"Álvaro 7"},hidden:false}, counter={textContent:""};
    harness.page.querySelector = selector => ({"[data-attribute-search]":search,"[data-temporal-export]":download,
        "[data-attribute-scope]":scope,"[data-attribute-count]":counter}[selector] || null);
    harness.page.querySelectorAll = selector => selector === "[data-attribute-player]" ? [card] : [];
    harness.run(`state.route="season-report"; state.seasonReportTab="attributes"; state.snapshotId=119;
        state.snapshots[0].career_date="2026-03-20";state.snapshots[1].career_date="2026-03-29";`);
    return {...harness,search,download,scope,card};
}

test("attribute report preserves zero wages and attributes, null bonus and year-only expiry", () => {
    const {run} = app();
    const report=attributeFixture();
    const markup=run(`attributePlayerMarkup(${JSON.stringify(report)},${JSON.stringify(report.players[0])})`);
    assert.match(markup,/Salário semanal importado/);
    assert.match(markup,/Equivalente anual/);
    assert.match(markup,/Somente ano registrado/);
    assert.match(markup,/attribute-change ">0<\/span>/);
    assert.doesNotMatch(markup,/2028-06-30/);
    run('state.status={settings:{language:"en-GB"}}');
    assert.match(run(`attributeContractMarkup(${JSON.stringify(report)},${JSON.stringify(report.players[0])})`),/Imported weekly wage/);
});

test("attribute report separates PlayStyles plus, missing captures, observed none and partial data", () => {
    const {run} = app(), report = attributeFixture();
    Object.assign(report.labels, {
        psMissing:["Não capturado neste snapshot","Not captured","No capturado"],
        psNone:["Nenhum registrado","None recorded","Ninguno registrado"],
        psPartial:["Captura parcial","Partial capture","Captura parcial"],
        psTitle:["PlayStyles e PlayStyles+","PlayStyles and PlayStyles+","PlayStyles y PlayStyles+"]
    });
    report.players[0].comparison.playStyles = {
        regular:{initial:{state:"absent",items:[]},current:{state:"recorded",items:[]},added:null,removed:null},
        plus:{initial:{state:"partial",items:["Finesse Shot+"]},
            current:{state:"recorded",items:["Low Driven Shot+","<unsafe>"]},added:null,removed:null}
    };
    const markup=run(`attributePlayStylesMarkup(${JSON.stringify(report)},${JSON.stringify(report.players[0].comparison)},true)`);
    assert.doesNotMatch(markup,/Não capturado neste snapshot/);
    assert.match(markup,/Nenhum registrado/);
    assert.match(markup,/Finesse Shot\+.*Captura parcial/);
    assert.match(markup,/Low Driven Shot\+/);
    assert.match(markup,/&lt;unsafe&gt;/);
    assert.doesNotMatch(markup,/<unsafe>/);
    run('state.status={settings:{language:"en-GB"}}');
    const english=run(`attributePlayStylesMarkup(${JSON.stringify(report)},${JSON.stringify(report.players[0].comparison)},true)`);
    assert.doesNotMatch(english,/Not captured/);
    assert.match(english,/None recorded/);
    assert.match(english,/Partial capture/);
    assert.match(english,/PlayStyles and PlayStyles\+/);
});

test("player PlayStyles are unified, prefer verified live values and never enter historical comparisons", () => {
    const {run} = app(), report = attributeFixture();
    Object.assign(report.labels, {
        psSaveTitle:["PlayStyles — leitura automática do save","PlayStyles — automatic save reading","PlayStyles — lectura automática del save"],
        psSaveNote:["Sem vínculo temporal com o corte","Without temporal link to cutoff","Sin vínculo temporal con el corte"],
        psSavePlayerAbsent:["Jogador não encontrado no save","Player not found in save","Jugador no encontrado en el save"],
        psSaveReason_save_changing:["Arquivo em gravação","File being written","Archivo guardándose"],
        psNone:["Nenhum registrado","None recorded","Ninguno registrado"]
    });
    report.savePlayStyles={state:"available",reason:null,candidateCount:1,skippedFiles:0,
        source:{fileName:"CmMgr<source>",fileModifiedAt:"2026-12-02T17:03:17+00:00",
            readAt:"2026-12-02T22:30:00+00:00",managerDisplayName:"Coach"}};
    report.players[0].savePlayStyles={state:"recorded",regular:{state:"recorded",items:["Quick Step"]},plus:{state:"recorded",items:[]}};
    report.players[0].comparison.playStyles={regular:{initial:{state:"absent",items:[]},current:{state:"recorded",items:["Finesse Shot"]},added:null,removed:null}};
    const historical=JSON.stringify(report.players[0].comparison);
    const player=run(`attributePlayerMarkup(${JSON.stringify(report)},${JSON.stringify(report.players[0])})`);
    assert.equal((player.match(/class="attribute-report-playstyles"/g)||[]).length,1);
    assert.doesNotMatch(player,/CmMgr|Fonte: save|leitura automática|PlayStyles dos snapshots|Finesse Shot/);
    assert.match(player,/Quick Step/);
    assert.match(player,/Nenhum registrado/);
    const monthly=run(`attributeComparisonMarkup(${JSON.stringify(report)},${historical},true)`);
    assert.doesNotMatch(monthly,/Quick Step|CmMgr/);
    assert.equal(JSON.stringify(report.players[0].comparison),historical);
    report.players[0].savePlayStyles.state="player_absent";
    assert.match(run(`attributePlayerPlayStylesMarkup(${JSON.stringify(report)},${JSON.stringify(report.players[0])})`),/Finesse Shot/);
    report.players[0].savePlayStyles.state="identity_mismatch";
    assert.doesNotMatch(run(`attributePlayerPlayStylesMarkup(${JSON.stringify(report)},${JSON.stringify(report.players[0])})`),/Quick Step/);
    report.savePlayStyles={state:"unavailable",reason:"save_changing",source:null,candidateCount:0,skippedFiles:1};
    assert.match(run(`attributePlayerPlayStylesMarkup(${JSON.stringify(report)},${JSON.stringify(report.players[0])})`),/Finesse Shot/);
    report.players[0].comparison.playStyles=undefined;
    assert.equal(run(`attributePlayStylesMarkup(${JSON.stringify(report)},${JSON.stringify(report.players[0].comparison)},true)`),"");
});

test("attribute report defaults to the selected first-team cutoff and exports the current search", async () => {
    const {run,requests,search,download,card}=attributeUI();
    const render=run('renderSeasonReport(()=>true)');
    assert.match(requests[0].path,/sporting-reports\/attributes\?season_index=0&snapshot_id=119&scope=professional$/);
    requests[0].resolve(attributeFixture());
    await render;
    search.value="alvaro";search.oninput();
    assert.equal(card.hidden,false);
    assert.equal(run('attributeReportContext.search'),"alvaro");
    const exporting=download.onclick();
    const params=new URL('http://local'+requests[1].path).searchParams;
    assert.equal(params.get('q'),'alvaro');
    assert.equal(params.get('snapshot_id'),'119');
    assert.equal(params.get('format'),'markdown');
    requests[1].reject(new Error('offline'));
    run('toast=()=>{}');
    await exporting;
    assert.equal(download.disabled,false);
});

test("a delayed attribute report cannot replace another route", async () => {
    const {page,run,requests}=attributeUI();
    const render=run('renderAttributeReport(()=>state.route==="season-report")');
    run('state.route="squad";content.innerHTML="new destination"');
    requests[0].resolve(attributeFixture());await render;
    assert.equal(page.innerHTML,"new destination");
});

test("monthly attribute details label OVR and potential without claiming a season interval", () => {
    const {run} = app(), report = attributeFixture();
    const markup = run(`attributeComparisonMarkup(${JSON.stringify(report)},${JSON.stringify(report.players[0].comparison)},true)`);
    assert.match(markup, /<h4>GER \/ Potencial<\/h4>/);
    assert.doesNotMatch(markup, /<h4>seasonDelta<\/h4>/);
});

test("attribute report history preserves scope, period, search and expanded player", () => {
    const {page,run}=attributeUI();
    const detail={dataset:{historyDetail:"attribute-player-7"},open:true};
    page.querySelectorAll=()=>[detail];
    run(`attributeReportContext={key:"1:119",scope:"season",search:"alvaro",selection:{mode:"month",month:"2026-03"}};
        state.history=[{careerId:1,snapshotId:119,route:"season-report",data:{}}];state.historyIndex=0;
        displayedHistoryEntry=state.history[0];rememberHistoryEntry();`);
    assert.equal(run('state.history[0].attributeReportContext.scope'),'season');
    assert.equal(run('state.history[0].attributeReportContext.selection.month'),'2026-03');
    assert.equal(run('state.history[0].attributeReportContext.search'),'alvaro');
    assert.equal(run('state.history[0].details[0]'),'attribute-player-7');
});

function comparisonUI() {
    const harness=app();
    harness.run(`
        state.route="player-comparison";
        const chosen={first:12,second:14,month:"2026-04",competition:"5",position:"ST",utilization:"starter",opponentDivision:"higher"};
        state.routeData={draft:{...chosen},applied:{...chosen},mode:"total"};
        state.history=[{route:state.route,data:state.routeData}];state.historyIndex=0;
        const fields=Object.fromEntries(Object.entries({...chosen,filter:""}).map(([key,value])=>[key,{value:String(value),innerHTML:""}]));
        const notice={textContent:"",hidden:true}, swap={disabled:false}, retry={focus(){}}, mode={value:"total",focus(){}};
        const output={innerHTML:"",isConnected:true,setAttribute(){},focus(){},querySelectorAll(){return []},querySelector(selector){return selector==="[data-comparison-retry]"?retry:selector==="[data-comparison-mode]"?mode:null}};
        const form={elements:{namedItem:key=>fields[key]},querySelector(selector){return selector===".comparison-message"?notice:swap}};
        content.querySelector=selector=>selector==="#playerCompareForm"?form:output;
        bindPlayerAndMatchLinks=()=>{};bindSortableTables=()=>{};
    `);
    return harness;
}

const comparisonOptions={players:[{player_ea_id:12,display_name:"A",registered_position:"ST"},
    {player_ea_id:14,display_name:"B",registered_position:"ST"}],months:["2026-04"],competitions:[{id:5,name:"Liga"}]};

test("comparison restores the applied filters and total mode, and saves mode changes in history",async()=>{
    const {run,requests}=comparisonUI();
    const render=run('renderPlayerComparison(()=>true)');
    requests[0].resolve(comparisonOptions);
    await new Promise(resolve=>setImmediate(resolve));
    const params=new URL('http://local'+requests[1].path).searchParams;
    assert.equal(params.get('position'),'ST');
    assert.equal(params.get('utilization'),'starter');
    assert.equal(params.get('opponentDivision'),'higher');
    assert.equal(params.get('month'),'2026-04');
    assert.equal(params.get('competition'),'5');
    requests[1].resolve(comparisonFixture());
    await render;
    assert.match(run('output.innerHTML'),/Gols<\/th>/);
    assert.doesNotMatch(run('output.innerHTML'),/Gols \/90<\/th>/);
    run('mode.value="per90";mode.onchange()');
    assert.equal(run('state.history[0].data.mode'),'per90');
    assert.equal(run('state.history[0].data.applied.utilization'),'starter');
    assert.match(run('output.innerHTML'),/Gols \/90<\/th>/);
});

test("comparison failure retains filters and retry uses the same applied selection",async()=>{
    const {run,requests}=comparisonUI();
    const render=run('renderPlayerComparison(()=>true)');
    requests[0].resolve(comparisonOptions);
    await new Promise(resolve=>setImmediate(resolve));
    requests[1].reject(new Error('temporary failure'));
    await render;
    assert.match(run('output.innerHTML'),/Tentar novamente/);
    run('retry.onclick()');
    assert.equal(requests[2].path,requests[1].path);
    requests[2].resolve(comparisonFixture());
    await new Promise(resolve=>setImmediate(resolve));
    assert.match(run('output.innerHTML'),/Resumo geral do período/);
    assert.equal(run('state.routeData.applied.opponentDivision'),'higher');
});

test("a comparison response cannot replace a newly opened route",async()=>{
    const {run,requests}=comparisonUI();
    const render=run('renderPlayerComparison(()=>state.route==="player-comparison")');
    requests[0].resolve(comparisonOptions);
    await new Promise(resolve=>setImmediate(resolve));
    run('state.route="player";output.innerHTML="Other player"');
    requests[1].resolve(comparisonFixture());
    await render;
    assert.equal(run('output.innerHTML'),'Other player');
});

test("historical line-ups, missing presets and feed counts retain their own source and date", () => {
    const {run} = app();
    const lineup = run(`renderSavedSquadLineup([{ea_player_id:7,display_name:"Goleiro",teamsheet_slot_raw:0}], "2026-03-29")`);
    assert.match(lineup, /<summary>Escalação gravada · 29\/03\/2026/);
    assert.match(lineup, /Dados parciais/);
    const savedTeam = run(`savedTeamSetupMarkup(null, [{ea_player_id:7,display_name:"Goleiro",teamsheet_slot_raw:0}], "2026-03-29")`);
    assert.match(savedTeam, /Escalações e táticas gravadas · 29\/03\/2026/);
    assert.match(savedTeam, /Nenhuma predefinição tática registrada neste corte/);
    assert.match(savedTeam, /Goleiro/);
    assert.match(run("careerFeedMarkup(null)"), /Nenhum registro do feed disponível até este corte/);
    const feed = run(`careerFeedMarkup({source:{observedCareerDate:"2026-03-25"},
        records:[{category:"news",key:"&code",count:4}],countsByCategory:{news:4}})`);
    assert.match(feed, /Captura do feed em 25\/03\/2026/);
    assert.match(feed, /texto e a data de cada ocorrência são indisponíveis/);
    assert.match(feed, /Notícias · 4 ocorrências/);
    assert.match(feed, /&amp;code/);
});

test("changing the saved sheet replaces its presets, players and roles in the same panel", () => {
    const {run, requests} = app();
    run(`const roster = [{ea_player_id:7,display_name:"Jogador & 7"},{ea_player_id:8,display_name:"Jogador 8"}];
        const setup = {source:{observedCareerDate:"2026-11-29"}, sheets:[
            {name:"Alternativa <2>",lineup:[{playerId:8,group:"xi",position:"RDM"},{playerId:7,group:"reserve"}],
             presets:[{name:"Posse",buildUp:"short_passing",lineHeight:50,
                 players:[{playerId:8,position:"RDM",role:"holding",focus:"defend"},{playerId:9,position:"GK"}]}]},
            {name:"Padrão PLYMOUTH ARGYLE",isDefault:true,
             lineup:[{playerId:7,group:"xi",position:"RDM"},{playerId:8,group:"bench"}],
             presets:[{name:"Sem XI",players:[]},
                 {name:"Padrão PLYMOUTH",formation:"4-2-3-1 (2)",buildUp:"balanced",lineHeight:70,active:true,
                  players:[{playerId:7,position:"RDM",role:"box_crasher",focus:"balanced"}]}]},
            {name:"Sem táticas",lineup:[{playerId:8,group:"xi",position:"GK"}],presets:[]}
        ]};
        const sheetControl = {value:""}, presetControl = {value:""}, detail = {innerHTML:"",querySelectorAll:()=>[]};
        const controls = {"[data-saved-sheet]":sheetControl,"[data-saved-preset]":presetControl,"[data-saved-team-detail]":detail};
        bindSavedTeamSetup({querySelector:key=>controls[key]}, setup, roster);`);
    const panel = run("savedTeamSetupMarkup(setup, roster, null)");
    assert.match(panel, /Escalações e táticas gravadas/);
    assert.match(panel, /Padrão PLYMOUTH ARGYLE · Padrão · time titular/);
    assert.match(panel, /Alternativa &lt;2&gt;/);
    assert.equal(run("sheetControl.value"), "1");
    assert.equal(run("presetControl.value"), "1");
    assert.match(run("presetControl.innerHTML"), /Padrão PLYMOUTH · Ativa/);
    assert.match(run("detail.innerHTML"), /4-2-3-1 \(2\)[\s\S]*Alta · 70/);
    assert.match(run("detail.innerHTML"), /RDM<\/span><\/th>\s*<td>.*Jogador &amp; 7.*<\/td><td>Volante Oportunista<\/td><td>Equilíbrio<\/td>/);
    run('presetControl.value = "0"; presetControl.onchange()');
    assert.match(run("detail.innerHTML"), /XI completo indisponível[\s\S]*Vagas da escalação[\s\S]*Banco · 1/);
    run('sheetControl.value = "0"; sheetControl.onchange()');
    assert.equal(run("presetControl.value"), "0");
    assert.match(run("presetControl.innerHTML"), /Posse/);
    assert.doesNotMatch(run("presetControl.innerHTML"), /PLYMOUTH/);
    assert.match(run("detail.innerHTML"), /Passes curtos[\s\S]*Jogador 8[\s\S]*Contenção<\/td><td>Defesa/);
    assert.match(run("detail.innerHTML"), /Jogador #9<\/td><td>Indisponível<\/td><td>Indisponível/);
    assert.match(run("detail.innerHTML"), /Reserva · 1[\s\S]*Jogador &amp; 7/);
    assert.doesNotMatch(run("detail.innerHTML"), /Volante Oportunista|Banco · 1/);
    run('sheetControl.value = "2"; sheetControl.onchange()');
    assert.equal(run("presetControl.disabled"), true);
    assert.match(run("detail.innerHTML"), /Sem predefinições registradas nesta escalação[\s\S]*GK[\s\S]*Jogador 8/);
    assert.equal(requests.length, 0);
});

test("the saved team panel follows the squad results", () => {
    const {run, page} = app();
    run(`const control = {dataset: {}, querySelector: () => null};
        content.querySelector = selector => selector === "[data-saved-team]" ? null : control;
        mountSquad({snapshot:{career_date:"2026-11-29"}, players:[]}, "ready");`);
    assert.match(page.innerHTML, /data-squad-results[\s\S]*class="squad-saved-team"[\s\S]*Escalações e táticas gravadas/);
});

test("preview opens earlier meetings at the observation and shows the saved squad separately", async () => {
    const {page, requests, run} = app();
    run('state.route = "match"; state.routeData = {id: 18};');
    const render = run("renderMatch(() => true)");
    requests[0].resolve({
        snapshot: {id: 113, managed_team_ea_id: 2, managed_team_name: "Away", career_date: "2026-03-20"},
        match: {fixture_id: 18, is_completed: 0, home_team_ea_id: 1, away_team_ea_id: 2,
            date: "2026-03-22", home_team_name: "Home", away_team_name: "Away"},
        preMatch: {meetings: [{fixture_id: 6, home_team_name: "Away", away_team_name: "Home",
            home_score: 1, away_score: 0, date: "2025-12-03", competition_name: "Cup"}],
            recent: [], opponentRecent: [{fixture_id: 8, home_team_ea_id: 1, away_team_ea_id: 3, date: "2026-03-19",
                home_team_name: "Home", away_team_name: "Other", home_score: 2, away_score: 0, competition_name: "League One"}],
            savedSquad: [{ea_player_id: 7, display_name: "Defender", teamsheet_slot_raw: 3}],
            selectionContext: {competition: "League One", league_calendar_order: 39, opponent_rank: 6,
                opponent_league: "League One", opponent_table: {position: 6, points: 65, matches_played: 40,
                    as_of_career_date: "2026-03-18"}, recent_team_game_count: 5,
                following_fixture: {fixture_id: 19, home_team_name: "Away", away_team_name: "Other", date: "2026-03-25"},
                days_until_following_game: 3},
            suggestedLineup: {shape: "4-4-2", approach: "rotation", factor: "short_interval",
                players: [{player_ea_id: 9, name: "Forward", slot: "ST", saved_group: "bench",
                    reason: "recent_load", recorded_minutes_last_team_games: 160, recorded_appearances_last_team_games: 3}]}
        },
    });
    await render;
    assert.equal(requests.length, 1);
    assert.match(page.innerHTML, /Pré-jogo/);
    assert.match(page.innerHTML, /Confrontos anteriores/);
    assert.match(page.innerHTML, /data-match="6" data-observation-snapshot="113"[^>]*>Away 1 × 0 Home/);
    assert.match(page.innerHTML, /Contexto da partida[\s\S]*?Classificação de liga[\s\S]*?>#6<[\s\S]*?65 pts[\s\S]*?18\/03\/2026/);
    assert.match(page.innerHTML, /Jogo seguinte · 3 dias[\s\S]*?data-match="19"/);
    assert.match(page.innerHTML, /Forma recente[\s\S]*?preview-outcome won[\s\S]*?Home 2 × 0 Other/);
    assert.match(page.innerHTML, /data-player="7"[^>]*>Defender/);
    assert.match(page.innerHTML, /XI sugerido pelo Atlas/);
    assert.match(page.innerHTML, /Banco → titular/);
    assert.match(page.innerHTML, /Rivalidade sem registro/);
    assert.match(page.innerHTML, /data-mode="next_match"[\s\S]*?data-snapshot-id="113" data-fixture-id="18"/);
    assert.doesNotMatch(page.innerHTML, /p0-match-players|data-mode="match"/);
});

test("match detail shows observed appearances even without verified career file participation", async () => {
    const {page, requests, run} = app();
    run('state.route = "match"; state.routeData = {id: 468217};');
    page.querySelectorAll = () => [];
    const rendered = run('renderMatch(() => true)');
    const match = {fixture_id: 468217, is_completed: 1, date: "2026-09-19", home_score: 1, away_score: 2,
        home_team_ea_id: 15, away_team_ea_id: 1929,
        home_team_name: "Queens Park Rangers", away_team_name: "Plymouth Argyle"};
    const player = (id, teamEaId, minutes) => ({playerEaId: id, teamEaId, stats: {minutes_played: minutes}});
    const players = [player(7, 15, 90), player(8, 1929, 65), player(9, 1929, 25),
        player(9, 1929, 25), player(10, 1929, 0)];
    requests[0].resolve({snapshot: {id: 144, managed_team_ea_id: 1929}, match,
        performances: [], saveParticipationTeamId: null, detailedStats: {available: true, players}});
    await rendered;
    assert.match(page.innerHTML, /Participação no MatchStats<\/strong> · Queens Park Rangers \(1\) · Plymouth Argyle \(2\)/);
    assert.match(page.innerHTML, /Participação no arquivo da carreira<\/strong> · Sem participação validada para esta partida/);
    const verifiedSave = run(`participationCoverageMarkup(1929, ${JSON.stringify(match)}, ${JSON.stringify(players)})`);
    assert.match(verifiedSave, /Participação no arquivo da carreira<\/strong> · Plymouth Argyle \(Registrada\)/);
    assert.doesNotMatch(verifiedSave, /Sem participação validada/);
});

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

test("partial career-file recovery describes the evidence for any rival in all supported languages", async () => {
    for (const [language, recovery] of [["pt-BR", /Dados recuperados do arquivo da carreira/],
        ["en-GB", /Data recovered from the career file/], ["es-ES", /Datos recuperados del archivo de la carrera/]]) {
        const {page, requests, run} = app();
        run(`state.status={settings:{language:${JSON.stringify(language)}}}; state.route="match";state.routeData={id:17}`);
        page.querySelectorAll = () => [];
        const render = run("renderMatch(() => true)");
        requests[0].resolve({
            snapshot: {id: 113, managed_team_ea_id: 2},
            match: {fixture_id: 17, is_completed: 1, date: "2026-03-20", home_score: 0, away_score: 1,
                home_team_ea_id: 1, away_team_ea_id: 2, home_team_name: "Different Rival", away_team_name: "Away"},
            performances: [],
            detailedStats: {available: true, partialRecovery: true, xgNote: "Source-specific xG note."},
        });
        await render;
        assert.match(page.innerHTML, recovery);
        assert.match(page.innerHTML, /Different Rival/);
        assert.match(page.innerHTML, /Source-specific xG note\./);
        assert.doesNotMatch(page.innerHTML, /Cultural|Direct FC26 match data/);
    }
});

test("the automatic match status reuses its revision and stops after navigation", async () => {
    const {run, requests} = app();
    run(`let current=true;
        const timers=[], note={}, output={querySelectorAll:()=>[]}, button={disabled:false};
        const controls={'[data-automatic-match-status]':note,'[data-commission-report-output]':output,'[data-commission-report]':button};
        const section={isConnected:true,querySelector:selector=>controls[selector]};
        globalThis.setTimeout=callback=>timers.push(callback);
        commissionReportMarkup=(report,snapshot)=>report.title+' @ '+snapshot;
        followAutomaticMatchReport(section,1,17,113,()=>current);`);
    assert.equal(requests[0].path, '/api/careers/1/commission/automatic-matches/17?snapshot_id=113&known=');
    requests[0].resolve({state:'queued',complete:false,revision:'limited',snapshot_id:113,result:{title:'Leitura inicial'}});
    await new Promise(resolve=>setImmediate(resolve));
    assert.equal(run('output.innerHTML'), 'Leitura inicial @ 113');
    run('timers.shift()()');
    assert.match(requests[1].path,/known=limited$/);
    run('current=false');
    requests[1].resolve({state:'ready',complete:true,revision:'complete',snapshot_id:113,result:{title:'Completa'}});
    await new Promise(resolve=>setImmediate(resolve));
    assert.equal(run('output.innerHTML'), 'Leitura inicial @ 113');
    assert.equal(run('timers.length'), 0);
});

test("a limited or failed automatic report does not poll after the job stops", async () => {
    for (const state of ["ready", "failed", "missing"]) {
        const {run, requests} = app();
        run(`let scheduled = 0;
            const controls = {'[data-automatic-match-status]':{},'[data-commission-report-output]':{},
                '[data-commission-report]':{disabled:false}};
            globalThis.setTimeout = () => scheduled++;
            followAutomaticMatchReport({isConnected:true,querySelector:key=>controls[key]},1,17,113,()=>true);`);
        requests[0].resolve({state, complete:false});
        await new Promise(resolve=>setImmediate(resolve));
        assert.equal(run("scheduled"), 0);
    }
});

test('UX-02 competition never infers a winner from missing or invalid scores', () => {
    const {run}=app();
    for (const value of [null, '', ' ', -1, 1.5, '1.5', true, 'Infinity', '0x1']) {
        const fixture={fixture_id:17,is_completed:1,home_team_ea_id:1,away_team_ea_id:2,
            home_team_name:'Home',away_team_name:'Away',home_score:2,away_score:value};
        const html=run(`competitionFixtureTable([${JSON.stringify(fixture)}])`);
        assert.doesNotMatch(html,/match-winner/);
        assert.match(html,/<b>2:–<\/b>/);
    }
    const html=run('competitionFixtureTable([{is_completed:1,home_score:2,away_score:0}])');
    assert.match(html,/<b>2:0<\/b>/); assert.match(html,/match-winner/);
});

test('UX-02 pending legacy string state does not expose scores or knockout decisions', () => {
    const {run}=app();
    const fixture={fixture_id:17,is_completed:'0',home_team_ea_id:1,away_team_ea_id:2,
        home_team_name:'Home',away_team_name:'Away',home_score:2,away_score:0,
        advanced_team_id:1,aggregate_score:'3:1',penalty_home_score:4,penalty_away_score:3};
    const html=run(`competitionFixtureTable([${JSON.stringify(fixture)}])`);
    assert.match(html,/<b>–<\/b>/);
    assert.doesNotMatch(html,/match-winner|knockout-advanced|knockout-decided|Aggregate|pens|Completed/);
    const cards=run(`renderMatchRows([${JSON.stringify(fixture)}])`);
    assert.match(cards,/Open/);assert.doesNotMatch(cards,/result-pill|<b>2<\/b>/);
});

test('UX-02 shared fixture presentation retains exact zero and rejects invalid numbers', () => {
    const {run}=app();
    for (const value of [0, '0', '00', '0.0', 2, '2', ' 2 ']) {
        const score=run(`fixtureScoreText({is_completed:1,home_score:${JSON.stringify(value)},away_score:0})`);
        assert.equal(score,`${Number(value)} : 0`);
    }
    for (const value of [null, '', ' ', false, true, [], {}, -1, '1.2', 1.5, 'NaN', 'Infinity', '0x1', '1.00000000000000001']) {
        const fixture={is_completed:1,home_score:value,away_score:0};
        assert.equal(run(`fixtureScoreText(${JSON.stringify(fixture)})`),'– : 0');
        const cards=run(`renderMatchRows([${JSON.stringify(fixture)}])`);
        assert.match(cards,/<b>–<\/b>/); assert.match(cards,/<b>0<\/b>/);
    }
    for (const status of [0, false, '0', null, '', 'unknown', 2]) {
        assert.equal(run(`fixtureScoreText({is_completed:${JSON.stringify(status)},home_score:2,away_score:0})`),'–');
    }
    assert.equal(run('fixtureScoreValue(Number.POSITIVE_INFINITY)'),null);
    assert.equal(run('fixtureScoreValue(Number.NaN)'),null);
    assert.equal(run('fixtureScoreValue(9007199254740992)'),null);
});

test('UX-02 recorded shootout stays separate from result and supports API and legacy fields', () => {
    const {run}=app();
    for (const penalties of [{home_penalties:0,away_penalties:3}, {penalty_home_score:0,penalty_away_score:3}]) {
        const fixture={is_completed:1,home_score:1,away_score:1,...penalties};
        const html=run(`competitionFixtureTable([${JSON.stringify(fixture)}])`);
        assert.match(html,/<b>1:1<\/b>/); assert.match(html,/0:3 pens/);
        assert.doesNotMatch(html,/match-winner|knockout-advanced/);
    }
    const fixture={is_completed:1,home_score:1,away_score:null,home_team_ea_id:1,
        advanced_team_id:1,decision_label:'Recorded decision'};
    const html=run(`competitionFixtureTable([${JSON.stringify(fixture)}])`);
    assert.match(html,/knockout-advanced/); assert.match(html,/Recorded decision/);
    assert.doesNotMatch(html,/match-winner/);
});

test('UX-02 match detail keeps a partial score unavailable and does not round it', async () => {
    const {run,page,requests}=app(); page.querySelectorAll=()=>[];
    run('state.route="match";state.routeData={id:17}');
    const task=run('renderMatch(()=>true)');
    requests[0].resolve({snapshot:{id:113}, match:{fixture_id:17,is_completed:1,
        home_score:1.5,away_score:0,home_team_name:'Home',away_team_name:'Away'}, performances:[]});
    await task;
    assert.match(page.innerHTML,/fixture-score">– : 0/);
    assert.doesNotMatch(page.innerHTML,/fixture-score">2 : 0/);
    assert.equal(requests.length,1);
});

test('match performances use verified save positions without replacing Live Editor minutes', async () => {
    const {run,page,requests}=app(); page.querySelectorAll=()=>[];
    run('state.route="match";state.routeData={id:17}');
    const task=run('renderMatch(()=>true)');
    const saveParticipation={position:'LCB',role:'starter_finished',minutesPlayedInternal:90,
        source:{kind:'fc26_save_mflp'}};
    const player=(id,team,extra)=>({player_ea_id:id,display_name:`Player ${id}`,match_team_ea_id:team,
        primary_position:'CB',actual_position:'CB',minutes_played:92,detailedStats:{minutes_played:92},...extra});
    requests[0].resolve({snapshot:{id:113,managed_team_ea_id:2}, match:{fixture_id:17,is_completed:1,
        home_team_ea_id:1,away_team_ea_id:2,home_score:0,away_score:3,home_team_name:'Home',away_team_name:'Away'},
        performances:[player(7,2,{saveParticipation,rating:7.42,detailedStats:{minutes_played:91,game_rating:7.4}}), player(8,2,{saveParticipation,actual_position:'RCB',
            actual_position_source:'career_playerlastmatchhistory_latest_match'}), player(9,1,{})]});
    await task;
    const row=id=>page.innerHTML.match(new RegExp(`<tr data-match-performance-player="${id}">[\\s\\S]*?</tr>`))?.[0]||'';
    assert.match(row(7), /data-sort="22"><span[^>]+>LCB<\/span><small[^>]+>Arquivo da carreira<\/small>/);
    assert.match(row(7), /data-sort="91"><strong>91<\/strong><small[^>]*>MatchStats<\/small>\s*<small[^>]*>Histórico da carreira · 92</);
    assert.match(row(7), /data-sort="7\.4"><strong>7,4<\/strong><small[^>]*>MatchStats<\/small>\s*<small[^>]*>Histórico da carreira · 7,42</);
    assert.match(page.innerHTML, /Maior nota registrada<\/span>.*<b>7,4<\/b>/);
    assert.match(row(8), /data-sort="20"><span[^>]+>RCB<\/span><small[^>]+>Histórico da carreira<\/small>/);
    assert.match(row(9), /data-sort="21"><span[^>]+>CB<\/span><small[^>]+>Cadastrada · posição na partida N\/D<\/small>/);
});

test('UX-02 missing completion state does not become a result or match preview', async () => {
    const {run,page,requests}=app();
    run('state.route="match";state.routeData={id:17}');
    const task=run('renderMatch(()=>true)');
    requests[0].resolve({snapshot:{id:113}, match:{fixture_id:17,is_completed:null,
        home_score:2,away_score:0,home_team_name:'<Home>',away_team_name:'Away'},
        preMatch:{selectionContext:{},suggestedLineup:{players:[]}}});
    await task;
    assert.match(page.innerHTML,/Sem registro/);assert.match(page.innerHTML,/&lt;Home&gt;/);
    assert.doesNotMatch(page.innerHTML,/fixture-score|match-preview|data-mode="next_match"|Agendado/);
    assert.equal(requests.length,1);
});

test('UX-02 dashboard and result list share partial scores without rounding or inventing zeros', async () => {
    const {run,page,requests}=app();
    page.querySelector=()=>({});
    const fixture={fixture_id:17,is_completed:1,home_score:1.5,away_score:0,
        home_team_name:'Home',away_team_name:'Away'};
    const dashboard=run('renderOverview(()=>true)');
    requests[0].resolve({snapshot:{id:113},recent:[fixture],upcoming:[],competitions:[],topPlayers:[],leaders:[],timeline:[]});
    await dashboard;
    assert.match(page.innerHTML,/Home – × 0 Away/);
    const list=run('renderMatchList("results",()=>true)');
    requests[1].resolve({snapshot:{id:113},completed:[fixture],upcoming:[],competitions:[]});
    await list;
    assert.match(page.innerHTML,/<b>– : 0<\/b>/);
    assert.doesNotMatch(page.innerHTML,/<b>2 : 0<\/b>/);
});

for (const [language,label,paused] of [
    ['pt-BR','Provedor configurado','provedor indisponível'],
    ['en-GB','Configured provider','provider is unavailable'],
    ['es-ES','Proveedor configurado','proveedor no está disponible'],
]) {
    test(`UX-02 commission identifies configuration without claiming provider availability in ${language}`,()=>{
        for (const [provider,name] of [['ollama','Ollama (local)'],['gemini','Gemini'],['groq','Groq']]) {
            const {run}=app();
            run(`state.status={settings:{language:${JSON.stringify(language)}}};state.llmProvider=${JSON.stringify(provider)}`);
            const markup=run('technicalCommission({snapshot_id:113,selectedSeasonIndex:1})');
            assert.ok(markup.includes(`${label}: ${name}`));
            assert.doesNotMatch(markup,/Local Ollama|Saved local report|Informe local guardado|Relatório local salvo/);
            assert.ok(!markup.includes(`status-badge good">${label}`));
            assert.ok(run('tr("retroPaused")').includes(paused));
            assert.doesNotMatch(run('tr("retroPaused")'),/Ollama/);
        }
    });
}

for (const [language,label,missing,saved,fresh] of [
    ['pt-BR','Provedor do relatório','Não registrado','relatório salvo','gerado agora'],
    ['en-GB','Report provider','Not recorded','cached report','generated now'],
    ['es-ES','Proveedor del informe','No registrado','informe guardado','recién generado'],
]) {
    test(`UX-02 saved and fresh reports retain their own provider independently of configuration in ${language}`,()=>{
        const {run}=app();
        run(`state.status={settings:{language:${JSON.stringify(language)}}};state.llmProvider="gemini"`);
        const base={mode:'match',model:'shared-model',report:{summary:{text:'Recorded facts',model_generated:false}}};
        for (const [provider,name] of [['ollama','Ollama (local)'],['gemini','Gemini'],['groq','Groq']]) {
            for (const cached of [true,false]) {
                const markup=run(`commissionReportMarkup(${JSON.stringify({...base,provider,cached})})`);
                assert.ok(markup.includes(`${label}: ${name}`));
                assert.ok(markup.includes(cached?saved:fresh));
                assert.equal((markup.match(/shared-model/g)||[]).length,1);
            }
        }
        const legacy=run(`commissionReportMarkup(${JSON.stringify({...base,model:'gemini-model',cached:true})})`);
        assert.ok(legacy.includes(`${label}: ${missing}`));
        assert.ok(legacy.includes('gemini-model'));
        assert.ok(!legacy.includes(`${label}: Gemini`),'A model name does not prove a provider');
        const lineup={mode:'next_match',provider:'groq',model:'shared-model',cached:true,
            report:{formation:{shape:'4-3-3',players:[]}}};
        const lineupMarkup=run(`commissionReportMarkup(${JSON.stringify(lineup)})`);
        assert.ok(lineupMarkup.includes(`${label}: Groq`));
        assert.ok(lineupMarkup.includes(saved));
        for (const extra of [{provider:'atlas'},{fallback:true},
                            {validation:{method:'deterministic source-bound match facts'}}]) {
            const markup=run(`commissionReportMarkup(${JSON.stringify({...base,...extra})})`);
            assert.ok(markup.includes(`${label}: Atlas`));
        }
        const unknown=run(`commissionReportMarkup(${JSON.stringify({...base,provider:'constructor',model:'<img src=x>'})})`);
        assert.ok(unknown.includes(`${label}: ${missing}`));
        assert.ok(unknown.includes('&lt;img src=x&gt;'));
        assert.doesNotMatch(unknown,/<img src=x>/);
    });
}

for (const language of ['pt-BR','en-GB','es-ES']) {
    test(`UX-02 Commission keeps unsupported rates unavailable and observed zero visible (${language})`,()=>{
        const {run}=app();run(`state.status={settings:{language:${JSON.stringify(language)}}}`);
        for (const [passing,shooting,expected] of [[null,null,'N/D'],[0,0,language==='en-GB'?'0.0 %':'0,0 %']]) {
            const data={snapshot_id:113,selectedSeasonIndex:1,players:[{player_ea_id:7,display_name:'Rate canary',position:'CM',
                metrics:{appearances:2,passes:30,passes_completed:8,shots:10,pass_accuracy_pct:passing,shot_accuracy_pct:shooting}}]};
            const markup=run(`technicalCommission(${JSON.stringify(data)},{state:'missing'})`);
            const cells=[...markup.matchAll(/<tr>([\s\S]*?)<\/tr>/g)].filter(match=>match[1].includes('Rate canary'))
                .map(match=>[...match[1].matchAll(/<td[^>]*>([\s\S]*?)<\/td>/g)].map(cell=>cell[1]))
                .find(row=>row.length===16);
            assert.ok(cells,'professional metrics row');
            assert.equal(cells[10],expected);
            assert.ok(cells[9].includes(expected==='N/D'?'N/D':language==='en-GB'?'0.0 %':'0,0 %'));
            assert.doesNotMatch(cells[10],/26[,.]7/);
        }
    });
}

function savedCommissionCard(harness, {sourceSnapshot=113, collective=true}={}) {
    const node=()=>({textContent:'',innerHTML:'',hidden:false,disabled:false,isConnected:true,dataset:{},
        querySelector(){return null},querySelectorAll(){return []}});
    const badge=node(),note=node(),review=node(),output=node(),action=node(),retry=node();
    action.dataset={mode:'team_identity',reportTarget:'commission-team',snapshotId:String(sourceSnapshot),forceRefresh:'0'};
    retry.dataset={snapshotId:String(sourceSnapshot)};
    action.hasAttribute=name=>name==='data-sport-reading';
    const slots={'[data-commission-cache-state]':badge,'[data-commission-cache-note]':note,
        '[data-commission-cache-review]':review,'[data-commission-report-output]':output,
        '[data-commission-report]':action,'[data-commission-cache-retry]':retry};
    const card={querySelector:selector=>slots[selector]||null};
    action.closest=retry.closest=selector=>collective&&selector==='[data-commission-card]'?card:null;
    harness.page.querySelector=selector=>selector==='[data-report-slot="commission-team"]'?output:slots[selector]||null;
    harness.page.querySelectorAll=selector=>selector==='[data-commission-report]'?[action]
        :collective&&selector==='[data-commission-cache-retry]'?[retry]:[];
    harness.run('bindCommissionReportActions(content)');
    return {badge,note,review,output,action,retry};
}

const supportedCommissionResult={available:true,mode:'team_identity',provider:'groq',model:'recorded-model',
    report:{summary:{text:'Supported current reading',model_generated:false}}};

for (const [language,ready,stale,missing,unavailable] of [
    ['pt-BR','Atualizado','Desatualizado','Sem relatório elegível','Não foi possível conferir'],
    ['en-GB','Up to date','Outdated','No eligible report','Could not verify'],
    ['es-ES','Actualizado','Desactualizado','Sin informe elegible','No se pudo verificar'],
]) {
    test(`UX-02 saved card states are localized and stale narratives stay hidden (${language})`,()=>{
        const {run}=app();run(`state.status={settings:{language:${JSON.stringify(language)}}}`);
        for (const [status,label] of [['ready',ready],['stale',stale],['missing',missing],['unavailable',unavailable]]) {
            const cache={state:status,result:{...supportedCommissionResult,review_required:true}};
            const view=run(`commissionSavedPresentation(${JSON.stringify(cache)},113)`);
            assert.equal(view.label,label);
            assert.equal(view.body.includes('Supported current reading'),status==='ready');
            assert.equal(!!view.review,status==='ready');
            const markup=run(`technicalCommission({snapshot_id:113,selectedSeasonIndex:1},${JSON.stringify(cache)})`);
            assert.ok(markup.includes(`>${label}</span>`));
            assert.ok(markup.includes('data-commission-cache-retry'));
            assert.doesNotMatch(markup,/status-badge (?:good|amber)">(?:ready|stale|missing|unavailable)</);
        }
    });
}

test('UX-02 malformed cache cannot authorize generation or claim a current report',async()=>{
    for (const cache of [null,{}, {state:'unknown'}, {state:'ready'}, {state:'ready',result:{report:{}}},
        {state:'ready',result:{...supportedCommissionResult,available:false}}, {state:'queued'}, {state:'running',job_id:23}]) {
        const {run,requests}=app();
        assert.equal(run(`commissionSavedState(${JSON.stringify(cache)})`),'unavailable');
        const pending=run('openRequestedReport(1,{snapshot_id:113,mode:"team_identity"},true,()=>true)');
        const rejected=assert.rejects(pending,/conferir/);
        requests[0].resolve(cache);await rejected;
        assert.equal(requests.length,1,'an unconfirmed lookup must not POST a job');
    }
});

test('UX-02 lookup rejection preserves statistics and offers only read retry',async()=>{
    const {run,page,requests}=app();
    const pending=run('loadAnalysis("commission",()=>true)');
    requests[0].resolve({snapshot_id:113,selectedSeasonIndex:1,managed_team_name:'Existing club',
        players:[{display_name:'Recorded player',minutes:300}],seasonOptions:[]});
    await new Promise(resolve=>setImmediate(resolve));requests[1].reject(new Error('controlled failure'));await pending;
    assert.match(page.innerHTML,/Recorded player/);assert.match(page.innerHTML,/Não foi possível conferir/);
    assert.match(page.innerHTML,/data-commission-report data-sport-reading[^>]* hidden>/);
    assert.match(page.innerHTML,/data-commission-cache-retry[^>]*>Consultar relatório salvo/);
    assert.equal(requests.length,2);assert.doesNotMatch(page.innerHTML,/status-badge good/);
});

test('UX-02 retry is read only and updates just the saved card',async()=>{
    const harness=app(),card=savedCommissionCard(harness);harness.page.scrollTop=210;
    for (const cache of [{state:'missing'},{state:'stale',result:supportedCommissionResult},
        {state:'ready',result:{...supportedCommissionResult,review_required:true}}]) {
        const offset=harness.requests.length,pending=card.retry.onclick();
        assert.equal(harness.requests[offset].options,undefined);
        assert.match(harness.requests[offset].path,/report-cache\?snapshot_id=113&mode=team_identity$/);
        harness.requests[offset].resolve(cache);await pending;
        assert.equal(harness.requests.length,offset+1);
        assert.equal(card.action.hidden,false);assert.equal(card.retry.hidden,true);
        assert.equal(card.action.dataset.forceRefresh,cache.state==='ready'?'1':'0');
        assert.equal(card.output.innerHTML.includes('Supported current reading'),cache.state==='ready');
        assert.equal(card.review.hidden,cache.state!=='ready');
        assert.equal(harness.page.scrollTop,210);
    }
    assert.match(card.output.innerHTML,/relatório salvo/);assert.match(card.output.innerHTML,/Groq/);
    const pending=card.retry.onclick();harness.requests.at(-1).reject(new Error('failure'));await pending;
    assert.equal(card.badge.textContent,'Não foi possível conferir');assert.equal(card.action.hidden,true);
    assert.equal(card.retry.hidden,false);assert.equal(card.retry.disabled,false);
});

test('UX-02 generation and refresh update state, origin and next action together',async()=>{
    const harness=app(),card=savedCommissionCard(harness);
    const pending=card.action.onclick();harness.requests[0].resolve({state:'missing'});
    await new Promise(resolve=>setImmediate(resolve));
    assert.equal(JSON.parse(harness.requests[1].options.body).force_refresh,false);
    harness.requests[1].resolve({status:'complete',result:supportedCommissionResult});await pending;
    assert.equal(card.badge.textContent,'Atualizado');assert.equal(card.action.textContent,'Atualizar leitura');
    assert.equal(card.action.dataset.forceRefresh,'1');assert.equal(card.action.disabled,false);
    assert.match(card.output.innerHTML,/gerado agora/);assert.match(card.output.innerHTML,/Groq/);
    const refresh=card.action.onclick();assert.match(harness.requests[2].path,/report-jobs$/);
    assert.equal(JSON.parse(harness.requests[2].options.body).force_refresh,true);
    harness.requests[2].resolve({status:'complete',result:{available:false,reason:'source_changed'}});await refresh;
    assert.equal(card.badge.textContent,'Desatualizado');assert.equal(card.action.dataset.forceRefresh,'0');
    assert.equal(card.output.innerHTML,'');assert.match(card.note.textContent,/mudanças nos dados/);
});

test('UX-02 refresh failure removes the current badge and requires read retry',async()=>{
    const harness=app(),card=savedCommissionCard(harness);card.action.dataset.forceRefresh='1';
    const pending=card.action.onclick();harness.requests[0].reject(new Error('controlled failure'));await pending;
    assert.equal(card.badge.textContent,'Não foi possível conferir');assert.equal(card.action.hidden,true);
    assert.equal(card.retry.hidden,false);assert.equal(card.action.disabled,false);
    assert.doesNotMatch(card.output.innerHTML,/Supported current reading/);
});

for (const status of ['queued','running']) {
    test(`UX-02 ${status} follows the existing job without POST`,async()=>{
        const harness=app(),card=savedCommissionCard(harness);
        harness.run('globalThis.setTimeout=callback=>callback()');
        const pending=card.action.onclick();harness.requests[0].resolve({state:status,job_id:'existing/job'});
        await new Promise(resolve=>setImmediate(resolve));
        assert.match(harness.requests[1].path,/report-jobs\/existing%2Fjob$/);
        assert.equal(harness.requests[1].options,undefined);
        harness.requests[1].resolve({status:'complete',result:supportedCommissionResult});await pending;
        assert.equal(harness.requests.length,2);assert.equal(card.badge.textContent,'Atualizado');
    });
}

for (const change of ['state.careerId=2','state.snapshotId=119','pageRenderVersion++']) {
    for (const actionName of ['retry','action']) {
        test(`UX-02 late ${actionName} is ignored after ${change}, even with connected old DOM`,async()=>{
            const harness=app(),card=savedCommissionCard(harness);card.action.dataset.forceRefresh='1';
            const pending=card[actionName].onclick();harness.run(change);
            const before=JSON.stringify(card);
            harness.requests[0].resolve(actionName==='retry'?{state:'ready',result:supportedCommissionResult}
                :{status:'complete',result:supportedCommissionResult});await pending;
            assert.equal(JSON.stringify(card),before);assert.equal(harness.requests.length,1);
        });
    }
}

test('UX-02 historical source cut remains valid within the unchanged global cut',async()=>{
    const harness=app(),card=savedCommissionCard(harness,{sourceSnapshot:77,collective:false});
    const pending=card.action.onclick();assert.match(harness.requests[0].path,/snapshot_id=77/);
    harness.requests[0].resolve({state:'ready',result:supportedCommissionResult});await pending;
    assert.match(card.output.innerHTML,/Supported current reading/);assert.equal(card.action.disabled,false);
    assert.equal(card.action.dataset.forceRefresh,'1');assert.equal(harness.requests.length,1);
});

test('UX-02 read failure never falls through to generation and late rejection cannot repaint',async()=>{
    for (const superseded of [false,true]) {
        const harness=app(),card=savedCommissionCard(harness);
        const pending=card.action.onclick();
        if (superseded) harness.run('pageRenderVersion++');
        const before=JSON.stringify(card);
        harness.requests[0].reject(new Error('lookup failed'));await pending;
        assert.equal(harness.requests.length,1);
        if (superseded) assert.equal(JSON.stringify(card),before);
        else { assert.equal(card.action.hidden,true);assert.equal(card.retry.hidden,false); }
    }
});

test('UX-02 legacy saved result and deterministic fallback keep their distinct states',async()=>{
    const harness=app(),card=savedCommissionCard(harness);
    const {available,...legacy}=supportedCommissionResult;
    const cached=card.action.onclick();harness.requests[0].resolve({state:'ready',result:legacy});await cached;
    assert.equal(card.badge.textContent,'Atualizado');assert.match(card.output.innerHTML,/relatório salvo/);
    const refresh=card.action.onclick();
    harness.requests[1].resolve({status:'complete',result:{available:false,
        deterministic:{...supportedCommissionResult,provider:'atlas',fallback:true}}});await refresh;
    assert.equal(card.badge.textContent,'Não foi possível conferir');assert.equal(card.action.hidden,true);
    assert.equal(card.retry.hidden,false);assert.match(card.output.innerHTML,/Resumo pelos dados do jogo/);
    assert.match(card.output.innerHTML,/Provedor do relatório: Atlas/);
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

test("player contract localizes unset squad roles in Brazilian Portuguese and preserves the exported code", async () => {
    for (const [language, rawRole, label, expected] of [
        ["pt-BR", -1, "Not set", "a definir"],
        ["pt-BR", 0, "Not set", "a definir"],
        ["pt-BR", null, "Not recorded", "Not recorded"],
        ["pt-BR", 2, "Important player", "Important player"],
        ["en-GB", -1, "Not set", "Not set"],
    ]) {
        const {page, requests, run} = app();
        run(`state.status={settings:{language:${JSON.stringify(language)}}};state.routeData={id:23,tab:"career"}`);
        const rendered = run("renderPlayer(() => true)");
        requests[0].resolve({snapshot:{career_date:"2026-03-20"}, player:{ea_player_id:23,display_name:"Player"},
            totals:{}, history:[], performances:[], awards:[], contract:{player_role_raw:rawRole,player_role_label:label}});
        await rendered;
        assert.ok(page.innerHTML.includes(`<b>${expected}<small class="raw-hint">Raw value ${rawRole ?? "–"}</small>`));
    }
});

test("player profile shows the weekly wage from base ratings while performance is pending", async () => {
    const {page, requests, run} = app();
    run('state.route="player";state.routeData={id:23}');
    const rendered = run("renderPlayer(() => true)");
    requests[0].resolve({snapshot:{career_date:"2026-03-20"}, player:{ea_player_id:23,display_name:"Player"},
        totals:{}, history:[], performances:[], storedDerivatives:{state:"recovery_pending"},
        financial:{own_club:false,weekly_wage:{source:"atlas_snapshot_wage_estimate",value:30100,annual:1565200,
            label:"Estimated weekly wage (Atlas, base overall)"}}});
    await rendered;
    assert.match(page.innerHTML, /Estimated weekly wage \(Atlas, base overall\)/);
    assert.match(page.innerHTML, /Wage\/week<\/b>&nbsp; €\s*30\.100/);
});

test("a MatchStats revision refreshes the open player at the same snapshot", async () => {
    const {page, requests, run} = app();
    run(`state.route = "player"; state.routeData = {id:246723};
        state.status = {snapshotCount:1, matchStats:{revision:"before"}, settings:{language:"pt-BR"}};
        state.careerClock = {careerDate:"2026-08-22"};
        updateSystemUi = () => {};
        render = () => renderPlayer(() => true);`);
    const profile = {snapshot:{career_date:"2026-08-22"}, player:{ea_player_id:246723,display_name:"Brendan Wiredu"},
        totals:{appearances:3}, history:[], performances:[{fixture_id:468168,date:"2026-08-15",minutes_played:90,
            home_team_name:"Plymouth Argyle",away_team_name:"Cardiff City"}]};
    const renderBefore = run("render()");
    requests[0].resolve(profile);
    await renderBefore;
    assert.match(page.innerHTML, /Cardiff City/);

    const polling = run("pollStatus()");
    assert.equal(requests[1].path, "/api/status");
    requests[1].resolve({snapshotCount:1, matchStats:{revision:"after"}, settings:{language:"pt-BR"}});
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(requests[2].path, "/api/careers/1/clock?view=summary");
    requests[2].resolve({careerDate:"2026-08-22"});
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(requests[3].path, "/api/snapshots/113/players/246723");
    const updated = {...profile, totals:{appearances:3,post_snapshot_appearances:1}, detailedMatches:[
        {fixtureId:482538,date:"2026-08-25",homeTeamName:"Plymouth Argyle",awayTeamName:"Oxford United",
            homeScore:4,awayScore:0,seasonIndex:2,postSnapshot:true,stats:{minutes_played:92,game_rating:8}},
        {fixtureId:474175,date:"2026-07-25",homeTeamName:"Plymouth Argyle",awayTeamName:"Cultural Leonesa",
            homeScore:7,awayScore:0,seasonIndex:2,partialRecovery:true,stats:{minutes_played:67}},
    ]};
    requests[3].resolve(updated);
    await polling;
    assert.match(page.innerHTML, /Plymouth Argyle 4–0 Oxford United/);
    assert.match(page.innerHTML, /1 após o snapshot/);
    assert.doesNotMatch(page.innerHTML, /Cardiff City/);
    assert.equal(run("state.snapshotId"), 113);

    run('state.routeData.tab = "matches"');
    const matches = run("render()");
    requests[4].resolve(updated);
    await matches;
    assert.match(page.innerHTML, /Plymouth Argyle 4–0 Oxford United/);
    assert.match(page.innerHTML, /Dados parciais/);
});

for (const [language,outside,empty,transition] of [
    ['pt-BR','Fora das fases observadas neste corte','Sem observação profissional comprovada neste corte.','Passagem observada'],
    ['en-GB','Outside the observed stages at this cutoff','No confirmed senior-squad observation at this cutoff.','Observed transition'],
    ['es-ES','Fuera de las etapas observadas en este corte','Sin observación profesional comprobada en este corte.','Transición observada'],
]) {
    test(`FUT-03 unconfirmed professional registration stays neutral without invented transition (${language})`,()=>{
        const {run}=app();run(`state.status={settings:{language:${JSON.stringify(language)}}}`);
        const journey={state:'outside_observed_stages',academy:[{career_date:'2025-07-01',overall:50,potential:75,
            primary_position:'CM',delta:{overall:null,potential:null}}],professional:[],transition:null,first_captured_appearance:null};
        const markup=run(`academyJourneyMarkup(${JSON.stringify(journey)})`);
        assert.ok(markup.includes(outside));assert.ok(markup.includes(empty));
        assert.ok(!markup.includes(`<h3>${transition}</h3>`));assert.doesNotMatch(markup,/data-match=/);
        assert.match(markup,/>50<\/td>/);
    });
}

for (const [language,title,note] of [
    ['pt-BR','Da academia ao profissional','a data exata da promoção não está registrada'],
    ['en-GB','From academy to senior squad','the exact promotion date is not recorded'],
    ['es-ES','De la cantera al profesional','no se registra la fecha exacta de promoción'],
]) {
    test(`FUT-03 existing development tab renders observed stages and captured appearance (${language})`,async()=>{
        const {run,page,requests}=app();
        page.querySelector=()=>null;
        run(`state.status={settings:{language:${JSON.stringify(language)}}};
             state.route='player';state.routeData={id:23,tab:'development'};`);
        const point=(date,overall,change)=>({career_date:date,overall,potential:80,primary_position:'CM',
            delta:{overall:change,potential:change==null?null:0}});
        const journey={state:'professional',academy:[point('2025-07-01',60,null),point('2025-08-01',61,1)],
            professional:[point('2025-08-02',62,null),point('2025-09-01',62,0)],
            transition:{last_academy:{date:'2025-08-01'},first_senior:{date:'2025-08-02'},exact_promotion_date:null},
            first_captured_appearance:{fixture_id:20,date:'2025-08-20',minutes_played:17,
                home_team_name:'Home',away_team_name:'<Away>'}};
        const rendered=run('renderPlayer(()=>true)');
        requests[0].resolve({snapshot:{career_date:'2025-09-01'},player:{ea_player_id:23,display_name:'Prospect'},
            totals:{},history:[],performances:[],academyJourney:journey});
        await rendered;
        assert.equal(requests.length,1);
        assert.ok(page.innerHTML.includes(title));assert.ok(page.innerHTML.includes(note));
        assert.match(page.innerHTML,/17 min/);assert.match(page.innerHTML,/data-match="20"/);
        assert.match(page.innerHTML,/&lt;Away&gt;/);
        assert.match(page.innerHTML,/OVR and POT/,'Existing development section is preserved');
        assert.equal(run('academyJourneyMarkup(null)'),'');
        const firstOnly=run(`academyJourneyMarkup(${JSON.stringify({state:'academy',academy:[point('2025-07-01',60,null)],professional:[],transition:null})})`);
        assert.doesNotMatch(firstOnly,/ min|data-match|class="delta|promotion_date/);
    });
}

test("FUT-02 player profile renders fixture goalkeeper context regardless of current position", async () => {
    for (const position of ['CB',null]) {
        for (const mode of ['eligible','multiple','absent']) {
            const {page,requests,run}=app();
            page.querySelector=()=>null;
            run('state.route="player";state.routeData={id:23,tab:"stats"}');
            const rendered=run('renderPlayer(()=>true)');
            const excluded=mode==='multiple';
            requests[0].resolve({snapshot:{career_date:'2026-03-20'},
                player:{ea_player_id:23,display_name:'Emergency keeper',primary_position:position},
                totals:{},history:[],performances:[],
                goalkeeperSeason:mode==='absent'?null:{sample:{appearances:1,
                    saveRate:excluded?0:1,savesPer90:excluded?0:1,excluded:excluded?1:0},
                    saveRatePct:excluded?null:0,savesPer90:excluded?null:0,
                    goalsConcededPer90:null,goalsPrevented:null,goalsPreventedPer90:null}});
            await rendered;
            if(mode==='absent') assert.doesNotMatch(page.innerHTML,/Goalkeeper context/);
            else {
                assert.match(page.innerHTML,/Goalkeeper context/);
                assert.match(page.innerHTML,/Fixtures with multiple goalkeepers do not contribute/);
                assert.ok(page.innerHTML.includes(excluded?'0 / 1 matches':'1 / 1 matches'));
                assert.ok(page.innerHTML.includes(excluded?'–':'0,0 %'));
            }
            assert.equal(requests.length,1);
            assert.doesNotMatch(page.innerHTML,/NaN|undefined/);
        }
    }
});

test("match and player history render the same MatchStats fields for direct and recovered rows", async () => {
    for (const partialRecovery of [false, true]) {
        const {run,page,requests} = app();
        page.querySelectorAll = () => [];
        run('state.route="match";state.routeData={id:17}');
        const task = run('renderMatch(()=>true)');
        const stats = {minutes_played:90, game_rating:7.4, expected_assists:0, dribbles_failed_derived:0,
            passes_intercepted:3, passes_incomplete_derived:4, offsides:0, blocks:2, shots_against:8,
            role:"starter_finished", actual_position:"RCB", actual_position_source:"last_match_players.csv",
            inferred_fields:partialRecovery ? ["game_rating","expected_assists","dribbles_failed_derived","role"] : []};
        const home = {interceptions:11, blocks:2, dribbles_failed_derived:0, offsides:0,
            inferred_fields:partialRecovery ? ["dribbles_failed_derived"] : []};
        const away = {interceptions:13, dribbles_failed_derived:2, offsides:0};
        if (partialRecovery) Object.assign(home,{xg:3.69});
        requests[0].resolve({snapshot:{id:183,managed_team_ea_id:1},match:{fixture_id:17,is_completed:1,
            home_team_ea_id:1,away_team_ea_id:2,home_score:2,away_score:0,home_team_name:"Home",away_team_name:"Away"},
            detailedStats:{available:true,partialRecovery,teams:[{teamEaId:1,stats:home},{teamEaId:2,stats:away}]},
            performances:[{player_ea_id:12,match_team_ea_id:1,display_name:"Player",rating:7.5,detailedStats:stats}]});
        await task;
        const comparison = page.innerHTML.match(/class="match-stat-comparison">(.*?)<div class="data-note">/s)[1];
        assert.match(comparison, /Bloqueios defensivos/);
        assert.match(comparison, /Offsides/);
        assert.match(comparison, /Failed dribbles/);
        assert.equal((comparison.match(/>Inferido</g)||[]).length,partialRecovery ? 1 : 0);
        assert.doesNotMatch(comparison,/Passes under pressure|Possession lost/);
        if (partialRecovery) {
            assert.match(comparison,/3,69/);
            assert.doesNotMatch(comparison,/NPK-xG/);
            assert.match(page.innerHTML,/7,4<\/strong><small[^>]*>Recuperação parcial/);
        }
        const drawer = page.innerHTML.match(/<details class="match-player-details".*?<\/details>/s)[0];
        const history = run(`detailedAggregateGroups(${JSON.stringify(stats)},true)`);
        for (const values of [drawer,history]) {
            assert.match(values,/Passes intercepted by opponent<\/span><strong>3/);
            assert.match(values,/Incomplete passes<\/span><strong>4/);
            assert.match(values,/xA<\/span><strong>0,00/);
            assert.equal((values.match(/status-badge warn/g)||[]).length,partialRecovery ? 4 : 0);
            if (partialRecovery) assert.match(values,/Failed dribbles<\/span><strong>0 <span[^>]*>Inferido/);
        }
    }
});

test("partial xA distinguishes missing data, measured zero and inferred zero", () => {
    const {run} = app();
    assert.equal(run("appearanceXa({})"), "–");
    assert.equal(run("appearanceXa({expected_assists:0})"), run("num(0,2)"));
    const estimated = run("appearanceXa({expected_assists:0, inferred_fields:['expected_assists']})");
    assert.match(estimated, /^0.*Inferido/);
    assert.equal(estimated, run("appearanceXa({expected_assists:0, expected_assists_inferred:true})"));
});

test("All values labels each inferred appearance metric, including inferred zeros", () => {
    const {run} = app();
    const stats = {
        game_rating: 6.58, role: "starter_substituted", replaced_by_player_id: 123,
        expected_assists: 0, expected_assists_inferred: true, shots: 4, yellow_card_events: 0,
        dribbles_failed_derived: 0, shots_against: 8, saves: 4, saves_inferred: true,
        goals_conceded: 2, save_success_pct_derived: 66.7, red_dismissals: null,
        inferred_fields: ["game_rating", "role", "replaced_by_player_id", "expected_assists",
            "yellow_card_events", "dribbles_failed_derived", "shots_against", "saves",
            "goals_conceded", "save_success_pct_derived", "red_dismissals"]
    };
    const history = run(`detailedPlayerMatchesView([{fixtureId:1,partialRecovery:true,stats:${JSON.stringify(stats)}}])`);
    const detail = history.match(/<summary>All values<\/summary>(.*?)<\/details>/s)[1];
    assert.match(detail, /6,58 .*Nota inferida/);
    assert.match(detail, /Titular, saiu durante a partida/);
    assert.match(detail, /data-player="123"/);
    assert.match(detail, /xA<\/span><strong>0,00 <span[^>]*>Inferido/);
    assert.match(detail, /Yellow cards<\/span><strong>0 <span[^>]*>Inferido/);
    assert.match(detail, /Failed dribbles<\/span><strong>0 <span[^>]*>Inferido/);
    assert.match(detail, /Shots<\/span><strong>4<\/strong>/);
    assert.doesNotMatch(detail, /Red cards/);
    assert.equal(detail.match(/status-badge warn/g).length, 10);
    assert.equal(history.match(/Nota inferida/g).length, 2);
    assert.equal(history.match(/0,00 <span[^>]*>Inferido/g).length, 2);
    assert.doesNotMatch(run(`detailedAggregateGroups(${JSON.stringify(stats)})`), /Inferido|Nota inferida|Yellow cards/);
});

test("All values preserves direct data and localizes per-field inference", () => {
    const {run} = app();
    const direct = run("detailedAggregateGroups({saves:3, expected_assists:0, yellow_card_events:0}, true)");
    assert.doesNotMatch(direct, /status-badge|Yellow cards/);
    assert.match(direct, /xA<\/span><strong>0,00<\/strong>/);
    for (const [language, badge] of [["en-GB","Estimated"], ["es-ES","Estimado"]]) {
        run(`state.status={settings:{language:"${language}"}}`);
        const detail = run("detailedAggregateGroups({saves:0, saves_inferred:true}, true)");
        assert.ok(detail.includes(">" + badge + "<"));
    }
});

test("the match table preserves distinct sources and missing values", () => {
    const {run} = app();
    const value = run("appearanceValue(7.42, 7.4)");
    assert.match(value, /<strong>7,4<\/strong>.*MatchStats/s);
    assert.match(value, /Histórico da carreira · 7,42</);
    assert.equal(run("appearanceValue(null, 8.135)"), "8,135");
    assert.equal(run("appearanceValue(0, 0)"), "0");
    assert.equal(run("appearanceValue(null, null)"), "–");
    assert.match(run('matchComparisonRow("Shots", null, 0)'), /class="left">–<.*<strong>0<\/strong>/s);
});

test("individual reports group supplied rate records without recomputing from appearance totals", () => {
    const {run} = app();
    const group = run(`reportStatGroups({matches:2, values:{ground_passes_completed:5, key_passes:0},
        coverage:{ground_passes_completed:2, key_passes:1}, rates:{
            ground_passes_completed:{foundation:"passes", perGame:2.5, perMinute:0.125, per90:11.25, minutes:40, games:2, coveragePct:50},
            key_passes:{foundation:"criacao", perGame:0, perMinute:0, per90:0, minutes:30, games:1, coveragePct:25}}}, 4)`);
    assert.match(group, /Criação[\s\S]*key_passes[\s\S]*0,000000\/min[\s\S]*25,0%/);
    assert.match(group, /ground_passes_completed[\s\S]*2,500\/jogo[\s\S]*0,125000\/min[\s\S]*11,250\/90[\s\S]*40 min · 50,0%/);
    assert.equal((group.match(/data-player-metric=/g) || []).length, 2);
});

test("individual report stats separate sources, retain a real zero and link to the exact fixture appearance", () => {
    const {run} = app();
    const stats = {appearances:3, matchesWithRating:2,
        strength:{own:70,opponent:73,gap:3,games:2,eligible:3,partial:1},
        regularity:{medianRating:7.5,ratingAtLeast7:100,ratingAtLeast8:50,ratingAtLeast9:0,
            counts:{ratingAtLeast7:2,ratingAtLeast8:1,ratingAtLeast9:0}},
        matchStats:{matches:2, values:{shots:0, passes:24, saves:5}, coverage:{shots:1, passes:2, saves:2}},
        careerFile:{matches:1, values:{ground_passes_completed:7}, coverage:{ground_passes_completed:1}},
        officialDeltas:{matches:1,values:{goals_derived:2},coverage:{goals_derived:1}},
        fixtures:[{fixtureId:1723,date:"2026-03-29",opponent:"Bradford",historyMinutes:90,detailedMinutes:91.25,
            historyRating:7.39,detailedRating:7.4,hasMatchStats:true}]};
    const card = run(`temporalPlayerStatisticsMarkup(${JSON.stringify(stats)}, 242289)`);
    assert.match(card, /Constância das notas[\s\S]*Mediana[\s\S]*7,5[\s\S]*≥ 9[\s\S]*\(0\/2\)/);
    assert.match(card, /GER em campo[\s\S]*70[\s\S]*73[\s\S]*2\/3[\s\S]*1 com GER parcial/);
    assert.match(card, /data-player-metric="shots"[\s\S]*?<strong>0 <small>\(1\/3\)/);
    assert.match(card, /Arquivo da carreira[\s\S]*?data-player-metric="ground_passes_completed"/);
    assert.match(card, /Diferença entre snapshots[\s\S]*?data-player-metric="goals_derived"/);
    assert.match(card, /data-match="1723"[\s\S]*?data-evidence-player="242289"/);
    assert.match(card, /<strong>91,25<\/strong>.*MatchStats<\/small>\s*<small[^>]*>Histórico da carreira · 90</);
    assert.match(card, /<strong>7,4<\/strong>.*MatchStats<\/small>\s*<small[^>]*>Histórico da carreira · 7,39</);
});

test("Commission links to the listed source at the selected observation and keeps unmatched facts as text", () => {
    const {run} = app();
    const markup = run(`commissionEvidenceLinks({fact_catalog: [
        {id:"match",value:{fixture_id:1723}},
        {id:"selected_match_player",value:{player_ea_id:242289}},
        {id:"match_evidence",label:"Cobertura"},
        {id:"season_totals",label:"Acumulado"}
    ]}, ["match", "selected_match_player", "match_evidence", "season_totals", "match"], 119)`);
    assert.equal((markup.match(/data-match="1723"/g) || []).length, 3);
    assert.match(markup, /data-evidence-section="result"\s+data-observation-snapshot="119"/);
    assert.match(markup, /data-evidence-section="appearance"\s+data-observation-snapshot="119"\s+data-evidence-player="242289"/);
    assert.match(markup, /data-evidence-section="coverage"[^>]*>Cobertura<\/button>/);
    assert.match(markup, /<span>Acumulado<\/span>/);
    const youth = `commissionEvidenceLinks({fact_catalog:[{id:"youth_profile",value:{player_ea_id:460025}}]}, ["youth_profile"], 121)`;
    assert.doesNotMatch(run(youth), /data-evidence-youth/);
    assert.match(run(`state.snapshotId = 121; ${youth}`), /data-evidence-youth="460025"/);
});

test("Commission evidence opens the matching player's group and focuses only that appearance", () => {
    const {page, run} = app();
    const panel = {hidden: true, dataset: {matchPerformancePanel: "secondary"}};
    const summary = {focus() { this.focused = true; }, scrollIntoView() { this.scrolled = true; }};
    const other = {open: false};
    const appearance = {open: false, closest: () => panel, querySelector: () => summary};
    page.querySelector = selector => {
        if (selector === '[data-history-detail="appearance-242289"]') return appearance;
        if (selector === '[data-history-detail="appearance-23"]') return other;
        if (selector === '[data-match-performance-team="secondary"]') return {click: () => { panel.hidden = false; }};
        return null;
    };
    run('const CSS = {escape: value => value}; focusReportEvidence({evidenceSection:"appearance", evidencePlayerId:242289});');
    assert.equal(panel.hidden, false);
    assert.equal(appearance.open, true);
    assert.equal(other.open, false);
    assert.equal(summary.focused, true);
    assert.equal(summary.scrolled, true);
});

for (const failure of [false, true]) {
    test(`a delayed manual-data ${failure ? "failure" : "response"} preserves Transfer history`, async () => {
        const {page, requests, run} = app();
        const old = run('state.route = "manual-data"; render()');
        const next = run('state.route = "transfers"; render()');
        assert.match(requests[0].path, /manual-data$/);
        assert.match(requests[1].path, /snapshots\/113\/transfers/);
        requests[1].resolve({seasonOptions: [], seasonIndex: 0, own: []});
        await next;
        assert.match(page.innerHTML, /Transfer history/);
        const displayed = page.innerHTML;
        if (failure) requests[0].reject(new Error("late failure"));
        else requests[0].resolve({seasons: [{id: 7}]});
        await old;
        assert.equal(page.innerHTML, displayed);
        assert.equal(run("state.manualSeasonId"), null);
    });
}

for (const route of ['transfers','loans']) {
    test(`UX-03 ${route} preserves legacy records without manual maintenance controls or reads`, async () => {
        const {page,requests,run}=app();
        run(`state.route=${JSON.stringify(route)};state.movementEditKind=${JSON.stringify(route==='loans'?'loan':'transfer')};state.movementEditId=9`);
        const render=run('render()');
        const item={source:'manual',manual_id:9,display_name:'Legacy player',direction:'Incoming',fee:0};
        requests[0].resolve({seasonOptions:[],seasonIndex:0,own:[item],all:[item],incoming:[item],outgoing:[],
            summary:{incoming:1,outgoing:0,imported:0,manual:1}});
        await render;
        assert.equal(requests.length,1);
        assert.doesNotMatch(requests[0].path,/manual-data/);
        assert.match(page.innerHTML,/Legacy player/);
        assert.match(page.innerHTML,/Manual/);
        assert.doesNotMatch(page.innerHTML,/data-movement-editor|movementManualForm|<form|Add historical (transfer|loan)/);
    });
}

for (const [language,missing,unavailable,partial,partialBalance,coverage] of [
    ['pt-BR','Sem registro','Indisponível','parcial','Saldo parcial','Taxas registradas'],
    ['en-GB','Not recorded','Unavailable','partial','Partial balance','Fees recorded'],
    ['es-ES','Sin registro','No disponible','parcial','Balance parcial','Importes registrados'],
]) {
    test(`UX-02 transfer money distinguishes absent, zero and partial fees in ${language}`,async()=>{
        const event=(direction,fee,index)=>({direction,fee,display_name:`Movement ${index}`,source:'manual'});
        const scenarios=[
            {kind:'empty',own:[]},
            {kind:'unknown',own:[event('Incoming',null,1),event('Outgoing',null,2)]},
            {kind:'zero',own:[event('Incoming',0,1),event('Outgoing',0,2)]},
            {kind:'partial',own:[event('Incoming',0,1),event('Incoming',null,2),event('Outgoing',50000,3)]},
            {kind:'negative',own:[event('Incoming',2000,1),event('Outgoing',1000,2)]},
            {kind:'one-sided',own:[event('Incoming',0,1)]},
        ];
        for (const scenario of scenarios) {
            const {page,requests,run}=app();
            run(`state.route="transfers";state.status={settings:{language:${JSON.stringify(language)}}}`);
            const pending=run('render()');
            requests[0].resolve({seasonOptions:[],seasonIndex:0,own:scenario.own,
                sourceSummary:{knownFees:99,unknownFees:99}});
            await pending;
            const cards=[...page.innerHTML.matchAll(/<div class="card metric-card">([\s\S]*?)<\/div>/g)].map(match=>match[1]);
            assert.equal(cards.length,3,scenario.kind);
            const values=cards.map(card=>card.match(/<strong class="metric-value[^"]*">(.*?)<\/strong>/)[1]);
            assert.equal(requests.length,1);
            assert.doesNotMatch(cards.join(''),/99/,'Only displayed own movements define fee coverage');
            for (const item of scenario.own) assert.ok(page.innerHTML.includes(item.display_name));
            if (scenario.kind==='empty') {
                assert.deepEqual(values,['–','–','–']);
                assert.doesNotMatch(cards.join(''),/0\/0|€/);
            } else if (scenario.kind==='unknown') {
                assert.deepEqual(values,[missing,missing,unavailable]);
                assert.doesNotMatch(cards.join(''),/€/);
                assert.ok(cards[2].includes(`${coverage}: 0/2`));
            } else if (scenario.kind==='partial') {
                assert.ok(cards[0].includes(partial));
                assert.ok(cards[2].includes(partialBalance));
                assert.ok(cards[2].includes(`${coverage}: 2/3`));
                assert.equal(values[0].replace(/\D/g,''),'0','A recorded zero remains known in a partial subtotal');
                assert.equal(values[2].replace(/\D/g,''),'50000');
                assert.ok(values[2].startsWith('+'));
                assert.ok(page.innerHTML.includes(missing));
            } else {
                assert.ok(values[0].includes('€'));
                assert.doesNotMatch(cards[2],new RegExp(partialBalance));
                if (scenario.kind==='negative') {
                    assert.ok(values[2].startsWith('−'));
                    assert.equal(values[2].replace(/\D/g,''),'1000');
                } else {
                    assert.ok(values[2].startsWith('+'));
                    assert.equal(values[2].replace(/\D/g,''),'0');
                    assert.ok(cards[2].includes(`${coverage}: ${scenario.kind==='zero'?'2/2':'1/1'}`));
                    if (scenario.kind==='one-sided') assert.equal(values[1],'–');
                    else assert.equal(values[1].replace(/\D/g,''),'0');
                }
            }
        }
    });
}

test("Transfer history counts verified cash and displays its origin without adding an agreement to the balance", async () => {
    const {page,requests,run}=app();
    run('state.route="transfers";state.status={settings:{language:"pt-BR"}}');
    const pending=run("render()");
    requests[0].resolve({seasonOptions:[],seasonIndex:2,own:[
        {direction:"Incoming",display_name:"Contratação",fee:500,currency:"EUR",
            feeProvenance:{kind:"fc26_save_transfer_fee",snapshotId:169}},
        {direction:"Outgoing",display_name:"Venda",fee:900,currency:"EUR",
            feeProvenance:{kind:"fc26_save_transfer_fee",snapshotId:169}},
        {direction:"Outgoing",display_name:"Valor a confirmar",fee:null},
        {direction:"Outgoing",display_name:"Acordo futuro",fee:2000,event_status:"Agreed",
            feeProvenance:{kind:"presigned_offer"}},
    ]});
    await pending;
    const cards=[...page.innerHTML.matchAll(/<div class="card metric-card">([\s\S]*?)<\/div>/g)].map(match=>match[1]);
    assert.match(cards[0], /500/);
    assert.match(cards[1], /900/);
    assert.match(cards[2], /Saldo parcial[\s\S]*\+€\s*400[\s\S]*2\/3/);
    assert.match(page.innerHTML, /Save FC 26 · histórico conferido/);
    assert.match(page.innerHTML, /Valor acordado/);
    assert.doesNotMatch(cards.join(""), /2\.000/);
});

for (const [language,scope] of [['pt-BR','histórico global visível neste corte'],
    ['en-GB','visible global history at this cutoff'],['es-ES','historial global visible en este corte']]) {
    test(`UX-02 loan totals explain visible scope in ${language}`, async () => {
        const {page,requests,run}=app();
        run(`state.route="loans";state.loanScope="all";state.status={settings:{language:${JSON.stringify(language)}}}`);
        const pending=run('render()');
        requests[0].resolve({seasonOptions:[],seasonIndex:0,incoming:[],outgoing:[],
            all:[{display_name:'Visible player',source:'snapshot'}],
            summary:{incoming:0,outgoing:0,imported:1,manual:0},
            sourceSummary:{imported:2},summaryScope:'visible_records'});
        await pending;
        assert.ok(page.innerHTML.includes(scope));
        assert.match(page.innerHTML,/Visible player/);
        assert.doesNotMatch(page.innerHTML,/sourceSummary|visible_records/);
    });
}

function manualReviewFixture() {
    return {seasons:[],competitions:[],stats:[],leagueFinishes:[],changes:[],backups:[],
        references:{players:[],teams:[],competitions:[],leagues:[]},
        reportSeasons:[{id:7,selection_value:'manual:7',season_index:0,start_year:2024,end_year:2025,label:'Legacy season',source_label:'Manual season',awardsAllowed:true},
            {id:8,selection_value:'manual:8',season_index:1,start_year:2025,end_year:2026,label:'Current season',source_label:'Imported + manual',awardsAllowed:false,awardsReason:'Season not complete'}],
        seasonAwards:[{id:9,manual_season_id:7,award_key:'custom:old-prize',award_label:'Old prize',player_ea_id:23,
            display_name:'<Legacy player>',reason:'Existing reason',related_transaction_id:77}],
        seasonReports:[{manual_season_id:7,summary_note:'<Legacy review>\nSecond line'},{manual_season_id:8,summary_note:'Current note'}],
        transactions:[{id:77,manual_season_id:8,display_name:'Legacy link in another season'}],
        awardCategories:[{key:'player_of_season',label:'Player of the Season'},{key:'custom',label:'Custom award'}]};
}

test('UX-03 season report preserves automatic awards and manual readings without editors or dead actions', () => {
    const {run}=app();
    const report={awards_available:true,awards:[{label:'Top scorer',display_name:'Automatic winner',value:'4 goals'}],
        manual:{awards:[{id:9,award_label:'Old prize',display_name:'Manual winner',reason:'<Legacy reason>'}],summaryNote:'<Legacy review>\nSecond line'}};
    const awards=run(`seasonReportAwards({seasonReport:${JSON.stringify(report)}})`);
    assert.match(awards,/Automatic winner/);assert.match(awards,/Manual winner/);
    assert.match(awards,/Tracker evaluation/);assert.match(awards,/Manager award/);
    assert.match(awards,/&lt;Legacy reason&gt;/);
    assert.doesNotMatch(awards,/<form|data-season-award-(copy|edit|delete)|Save award/);
    const overview=run(`seasonReportOverview({possessionShare:{},seasonReport:${JSON.stringify(report)}})`);
    assert.match(overview,/&lt;Legacy review&gt;\nSecond line/);
    assert.doesNotMatch(overview,/<form|data-season-report-note-form|Save note/);
});

test('UX-03 Data preserves season review, prize and legacy transfer link while keeping current prizes locked', async () => {
    const {page,requests,run}=app();
    run('state.route="manual-data";state.manualTab="season-review";state.manualReportSeasonSelection="manual:7";bindManualData=()=>{};bindManualSeasonReview=()=>{}');
    const pending=run('render()');requests[0].resolve(manualReviewFixture());await pending;
    assert.equal(requests.length,1,'Administration does not load sporting calculations or Commission');
    assert.match(page.innerHTML,/data-manual-report-season/);
    assert.match(page.innerHTML,/value="manual:7" selected/);
    assert.match(page.innerHTML,/&lt;Legacy player&gt;/);
    assert.match(page.innerHTML,/&lt;Legacy review&gt;\nSecond line/);
    assert.match(page.innerHTML,/value="77"/,'An existing cross-season manual transfer link remains editable');
    assert.match(page.innerHTML,/data-season-award-form/);
    assert.match(page.innerHTML,/data-season-award-edit=/);
    run('state.manualReportSeasonSelection="manual:8"');
    const current=run(`manualSeasonReviewSection(${JSON.stringify(manualReviewFixture())})`);
    assert.match(current,/Season not complete/);assert.match(current,/Current note/);
    assert.match(current,/data-season-report-note-form/);
    assert.doesNotMatch(current,/data-season-award-form|data-season-award-edit|data-season-award-delete/);
    run('state.manualReportSeasonSelection="snapshot:0:2024";state.snapshots[0].season_index=1');
    assert.equal(run(`manualSeasonReviewContext(${JSON.stringify(manualReviewFixture())}).season.id`),7,
        'The imported choice remains on its new overlay after saving, even with another global season');
    assert.doesNotMatch(run('manualSeasonReviewSection({reportSeasons:[]})'),/<form/);
});

test('UX-03 manual award edit, save, clear and confirmed delete retain the selected season and IDs', async () => {
    const {requests,run}=app();
    run(`state.manualReportSeasonSelection='manual:7';state.snapshots[0].season_index=1;
        const fields=Object.fromEntries(['id','awardKey','awardLabel','playerEaId','displayName','relatedTransactionId','reason'].map(name=>[name,{value:'',addEventListener(){}}]));
        const selection={textContent:''},results={hidden:true},clear={},edit={dataset:{seasonAwardEdit:encodeURIComponent(JSON.stringify({id:9}))}},remove={dataset:{seasonAwardDelete:'9'}};
        const form={addEventListener(){},scrollIntoView(){},reset(){for(const field of Object.values(fields))field.value='';},querySelector(selector){
            if(selector==='[data-manual-player-search]')return fields.displayName;
            if(selector==='[data-manual-player-results]')return results;
            if(selector==='[data-manual-player-selection]')return selection;
            if(selector==='[data-manual-award-clear]')return clear;
            const name=selector.match(/name='([^']+)'/);return name?fields[name[1]]:null;
        }};
        content.querySelector=selector=>selector==='[data-season-award-form]'?form:null;
        content.querySelectorAll=selector=>selector==='[data-season-award-edit]'?[edit]:selector==='[data-season-award-delete]'?[remove]:[];
        globalThis.FormData=class {forEach(fn){Object.entries(fields).forEach(([name,field])=>fn(field.value,name))}};
        globalThis.confirm=()=>false;const notices=[];toast=message=>notices.push(message);render=async()=>{};`);
    run(`bindManualSeasonReview(${JSON.stringify(manualReviewFixture())});edit.onclick()`);
    assert.equal(run('fields.id.value'),'9');assert.equal(run('fields.awardKey.value'),'custom');
    assert.equal(run('fields.awardLabel.value'),'Old prize');assert.equal(run('fields.playerEaId.value'),'23');
    assert.equal(run('fields.relatedTransactionId.value'),'77');
    const save=run('form.onsubmit({preventDefault(){}})');
    assert.equal(requests[0].path,'/api/careers/1/manual-data/awards/save');
    const payload=JSON.parse(requests[0].options.body);
    assert.equal(payload.seasonId,7);assert.equal(payload.seasonIndex,undefined);
    assert.equal(payload.id,'9');assert.equal(payload.playerEaId,'23');assert.equal(payload.relatedTransactionId,'77');
    requests[0].resolve({id:9});await save;
    await run('remove.onclick()');assert.equal(requests.length,1);
    run('confirm=()=>true');const deletion=run('remove.onclick()');
    assert.deepEqual(JSON.parse(requests[1].options.body),{id:9});
    requests[1].reject(new Error('Delete unavailable'));await deletion;
    assert.match(run('notices.at(-1)'),/Delete unavailable/);
    const retry=run('remove.onclick()');requests[2].resolve({ok:true});await retry;
    run('clear.onclick()');assert.equal(run('fields.id.value'),'');assert.equal(run('fields.playerEaId.value'),'');
});

test('UX-03 season note uses imported administrative selection, retries errors and ignores another career', async () => {
    const {requests,run}=app();
    run(`state.manualReportSeasonSelection='snapshot:0:2024';state.snapshots[0].season_index=1;
        const note={addEventListener(){}};
        content.querySelector=selector=>selector==='[data-season-report-note-form]'?note:null;
        globalThis.FormData=class {forEach(fn){fn('Existing review','summaryNote')}};
        const notices=[];let renders=0;toast=message=>notices.push(message);render=async()=>{renders++};`);
    const data=manualReviewFixture();data.reportSeasons=[{selection_value:'snapshot:0:2024',season_index:0,start_year:2024,awardsAllowed:false}];
    run(`bindManualSeasonReview(${JSON.stringify(data)})`);
    const first=run('note.onsubmit({preventDefault(){}})');
    assert.equal(requests[0].path,'/api/careers/1/manual-data/season-report/save');
    assert.deepEqual(JSON.parse(requests[0].options.body),{seasonIndex:0,summaryNote:'Existing review'});
    requests[0].reject(new Error('Note unavailable'));await first;
    assert.match(run('notices.at(-1)'),/Note unavailable/);
    const second=run('note.onsubmit({preventDefault(){}})');requests[1].resolve({ok:true});await second;
    assert.equal(run('renders'),1);
    const switched=run('note.onsubmit({preventDefault(){}})');run('state.careerId=2');
    requests[2].resolve({ok:true});await switched;
    assert.equal(run('renders'),1);
});

test('UX-03 club profile retains alias, original name and media without a maintenance form', async () => {
    const {page,requests,run}=app();
    run('state.route="club";state.routeData={id:10};state.clubTab="media"');
    const pending=run('renderClub(()=>true)');
    requests[0].resolve({team:{ea_team_id:10,team_name:'Original club',stadium_capacity:20000},
        leagueState:{},identity:{stadiums:[{name:'Existing stadium',variants:[]}]},summary:{}});
    requests[1].resolve({items:[{eaTeamId:10,displayName:'<Custom club>',originalName:'Original club',overridden:true,note:'Existing note'}]});
    await pending;
    assert.match(page.innerHTML,/&lt;Custom club&gt;/);
    assert.match(page.innerHTML,/Snapshot name: Original club/);
    assert.match(page.innerHTML,/Existing stadium/);
    assert.match(page.innerHTML,/Existing note/);
    assert.match(page.innerHTML,/Manually adjusted/);
    assert.doesNotMatch(page.innerHTML,/<form|data-club-name-(form|reset)|Save club name/);
});

test("club profile distinguishes unavailable opponent wages from weekly amounts", async () => {
    async function clubMarkup(teamId, tab, weeklyWage) {
        const {page,requests,run}=app();
        run(`state.route="club";state.routeData={id:${teamId}};state.clubTab="${tab}"`);
        const pending=run("renderClub(()=>true)");
        requests[0].resolve({snapshot:{managed_team_ea_id:10},team:{ea_team_id:teamId,team_name:"Club"},
            squad:[{ea_player_id:1,display_name:"Player",weekly_wage:weeklyWage}],
            summary:{squad_count:1,wage_total:weeklyWage}});
        requests[1].resolve({items:[]});
        await pending;
        return page.innerHTML;
    }
    assert.match(await clubMarkup(20,"overview",null),/Wages<\/span><strong class="metric-value amber">–<\/strong>/);
    assert.match(await clubMarkup(20,"squad",null),/title="">–<\/td><td>–<\/td>/);
    assert.match(await clubMarkup(20,"squad",0),/title="">€\s*0<\/td>/);
    assert.match(await clubMarkup(20,"squad",30100),/title="">€\s*30\.100<\/td>/);
    assert.match(await clubMarkup(20,"overview",457100),/Wages<\/span><strong class="metric-value amber">€\s*457\.100<\/strong>/);
    assert.match(await clubMarkup(10,"overview",1500),/Wages<\/span><strong class="metric-value amber">€2k<\/strong>/);
    assert.match(await clubMarkup(10,"squad",null),/title="">€0<\/td>/);
});

test('UX-03 club-name maintenance is explicit and preserves the selected alias and note', async () => {
    const {page,requests,run}=app();
    run('state.route="manual-data";state.manualTab="club-names";state.manualClubNameId=20;bindManualData=()=>{};bindManualClubNames=()=>{}');
    const pending=run('render()');
    requests[0].resolve({seasons:[],competitions:[],stats:[],transactions:[],leagueFinishes:[],changes:[],backups:[],references:{teams:[],competitions:[],leagues:[]}});
    await new Promise(resolve=>setImmediate(resolve));
    assert.equal(requests[1].path,'/api/careers/1/club-names');
    requests[1].resolve({items:[{eaTeamId:10,displayName:'Other',originalName:'Other'},
        {eaTeamId:20,displayName:'<Custom>',originalName:'Original',overridden:true,note:'Legacy "note"'}]});
    await pending;
    assert.match(page.innerHTML,/data-manual-club-name/);
    assert.match(page.innerHTML,/value="20" selected/);
    assert.match(page.innerHTML,/name="eaTeamId" value="20"/);
    assert.match(page.innerHTML,/value="&lt;Custom&gt;"/);
    assert.match(page.innerHTML,/Legacy &quot;note&quot;/);
    assert.match(page.innerHTML,/data-club-name-reset="20"/);
    assert.match(page.innerHTML,/independent of the selected snapshot/);
    assert.doesNotMatch(page.innerHTML,/id="manualSeasonForm"/);
    run('state.manualClubNameId=999');
    assert.doesNotMatch(run('manualClubNamesSection({items:[]})'),/<form/);
});

test('UX-03 a delayed club-name response cannot replace another view', async () => {
    const {page,requests,run}=app();
    run('state.route="manual-data";state.manualTab="club-names"');
    const pending=run('render()');
    requests[0].resolve({seasons:[],competitions:[],stats:[],transactions:[],leagueFinishes:[],changes:[],backups:[],references:{teams:[],competitions:[],leagues:[]}});
    await new Promise(resolve=>setImmediate(resolve));
    run('state.route="transfers"');
    page.innerHTML='Transfer history';
    requests[1].resolve({items:[{eaTeamId:10,displayName:'Late club'}]});
    await pending;
    assert.equal(page.innerHTML,'Transfer history');
});

test('UX-03 club-name save and confirmed reset preserve API payloads and recover from failure', async () => {
    const {requests,run}=app();
    run(`state.manualTab='club-names';
        const selection={value:'20'},form={},reset={dataset:{clubNameReset:'20'}};
        const values={eaTeamId:'20',displayName:'  Custom club  ',note:'Legacy note'};
        content.querySelector=selector=>selector==='[data-club-name-form]'?form:selector==='[data-manual-club-name]'?selection:null;
        content.querySelectorAll=selector=>selector==='[data-club-name-reset]'?[reset]:[];
        globalThis.FormData=class {get(name){return values[name]}};
        globalThis.confirm=()=>false;const notices=[];toast=message=>notices.push(message);
        loadSnapshots=async()=>{};fillSelectors=()=>{};updateSystemUi=()=>{};render=async()=>{};
        applyClubAliasLocally=()=>{};bindManualClubNames();`);
    const save=run('form.onsubmit({preventDefault(){}})');
    assert.equal(requests[0].path,'/api/careers/1/club-names/save');
    assert.deepEqual(JSON.parse(requests[0].options.body),{eaTeamId:20,displayName:'Custom club',note:'Legacy note'});
    requests[0].resolve({ok:true});await new Promise(resolve=>setImmediate(resolve));
    assert.equal(requests[1].path,'/api/careers');requests[1].resolve([]);await save;
    await run('reset.onclick()');assert.equal(requests.length,2,'Cancel does not delete the alias');
    run('confirm=()=>true');const restore=run('reset.onclick()');
    assert.equal(requests[2].path,'/api/careers/1/club-names/delete');
    assert.deepEqual(JSON.parse(requests[2].options.body),{eaTeamId:20});
    requests[2].reject(new Error('Reset unavailable'));await restore;
    assert.match(run('notices.at(-1)'),/Reset unavailable/);
    const retry=run('reset.onclick()');requests[3].resolve({ok:true});await new Promise(resolve=>setImmediate(resolve));
    requests[4].resolve([]);await retry;
    const switched=run('form.onsubmit({preventDefault(){}})');run('state.careerId=2');
    requests[5].resolve({ok:true});await switched;
    assert.equal(requests.length,6,'A late save does not reload another career');
});

test('UX-03 player statistics and development retain readings without maintenance forms', async () => {
    for (const tab of ['stats','development']) {
        const {page,requests,run}=app();
        run(`state.route='player';state.routeData={id:23,tab:${JSON.stringify(tab)}}`);
        const rendered=run('renderPlayer(()=>true)');
        requests[0].resolve({snapshot:{career_date:'2025-09-01'},player:{ea_player_id:23,display_name:'Prospect'},
            totals:{},history:[],performances:[],
            seasonStats:[{competition_name:'Legacy competition',source:'manual',appearances:3,goals:2}],
            developmentHistory:[{source:'manual',overall:62,potential:84,effective_date:'2025-08-01',season_label:'Legacy season'}],
            manualEditor:{seasons:[{id:1}],competitions:[{id:7,manual_season_id:1}],stats:[{id:5}],development:[{id:6}]}});
        await rendered;
        assert.equal(requests.length,1);
        assert.doesNotMatch(page.innerHTML,/<form|data-player-stat-|data-player-development-|Add statistics directly|Add OVR and POT/);
        assert.match(page.innerHTML,tab==='stats'?/Legacy competition/:/Legacy season/);
        assert.match(page.innerHTML,/Manual/);
    }
});

test('UX-03 Data opens development for imported seasons without creating a manual season first', async () => {
    const {page,requests,run}=app();
    run('state.route="manual-data";state.manualTab="development";bindManualData=()=>{};bindManualDevelopmentEditor=()=>{}');
    const pending=run('render()');
    requests[0].resolve({seasons:[],competitions:[],stats:[],transactions:[],leagueFinishes:[],
        developmentSeasons:[{selection_value:'snapshot:0:2025',label:'2025/26',source_label:'Imported season'}],
        developments:[{id:9,manual_season_id:7,display_name:'<Legacy player>',player_ea_id:23,season_label:'Old season',
            effective_date:'2024-08-01',overall:62,potential:84}],
        changes:[],backups:[],references:{teams:[],competitions:[],leagues:[]}});
    await pending;
    assert.equal(requests.length,1);
    assert.match(page.innerHTML,/id="playerDevelopmentForm"/);
    assert.match(page.innerHTML,/value="snapshot:0:2025"/);
    assert.match(page.innerHTML,/data-manual-player-search/);
    assert.match(page.innerHTML,/Choose a search result linked to an EA ID/);
    assert.match(page.innerHTML,/&lt;Legacy player&gt;/);
    assert.match(page.innerHTML,/data-player-development-edit="9"/);
    assert.doesNotMatch(page.innerHTML,/id="manualSeasonForm"|value="undefined"|value="null"/);
});

test('UX-03 Data development edit, clear and save use the selected player and existing contract', async () => {
    const {requests,run}=app();
    run(`const fields=Object.fromEntries(['id','displayName','playerEaId','seasonSelection','stage','stageLabel',
        'effectiveDate','overall','potential','notes'].map(name=>[name,{value:'',addEventListener(){}}]));
        fields.stage.value='season_start';fields.seasonSelection.value='snapshot:0:2025';
        const selection={textContent:''}, results={hidden:true,innerHTML:''}, edit={dataset:{playerDevelopmentEdit:'9'}}, clear={};
        const form={addEventListener(){},scrollIntoView(){},querySelector(selector){
            if(selector==='[data-manual-player-search]')return fields.displayName;
            if(selector==='[data-manual-player-results]')return results;
            if(selector==='[data-manual-player-selection]')return selection;
            if(selector==='[data-player-development-reset]')return clear;
            const name=selector.match(/name='([^']+)'/);return name?fields[name[1]]:null;
        }};
        content.querySelector=selector=>selector==='#playerDevelopmentForm'?form:null;
        content.querySelectorAll=selector=>selector==='[data-player-development-edit]'?[edit]:[];
        globalThis.FormData=class {forEach(fn){Object.entries(fields).forEach(([name,field])=>fn(field.value,name))}};
        globalThis.localStorage={getItem:()=>null,setItem(){}};
        const notices=[];toast=message=>notices.push(message);render=async()=>{};
        bindManualDevelopmentEditor({developments:[{id:9,manual_season_id:7,display_name:'Legacy player',player_ea_id:23,
            stage:'custom',stage_label:'Observation',effective_date:'2024-08-01',overall:62,potential:84,notes:'Legacy note'}]});
        edit.onclick();`);
    assert.deepEqual(JSON.parse(run('JSON.stringify(Object.fromEntries(Object.entries(fields).map(([k,v])=>[k,v.value])))')),
        {id:'9',displayName:'Legacy player',playerEaId:'23',seasonSelection:'manual:7',stage:'custom',stageLabel:'Observation',
            effectiveDate:'2024-08-01',overall:'62',potential:'84',notes:'Legacy note'});
    run('clear.onclick()');
    assert.equal(run('fields.playerEaId.value'),'');
    assert.equal(run('fields.overall.value'),'');
    await run('form.onsubmit({preventDefault(){}})');
    assert.equal(requests.length,0,'An unlinked name is not posted as a player');
    run('edit.onclick();fields.overall.value="63"');
    const saved=run('form.onsubmit({preventDefault(){}})');
    assert.equal(requests[0].path,'/api/careers/1/manual-data/development/save');
    assert.deepEqual(JSON.parse(requests[0].options.body),{id:'9',displayName:'Legacy player',playerEaId:'23',
        seasonSelection:'manual:7',stage:'custom',stageLabel:'Observation',effectiveDate:'2024-08-01',overall:'63',potential:'84',notes:'Legacy note'});
    requests[0].resolve({id:9});await saved;
});

test('UX-03 historical maintenance remains available under Data with the existing editor', async () => {
    const {page,requests,run}=app();
    run('state.route="manual-data";state.manualTab="transactions";bindManualData=()=>{}');
    const render=run('render()');
    requests[0].resolve({seasons:[{id:7,season_index:0,start_year:2025,end_year:2026}],competitions:[],stats:[],
        transactions:[{id:9,manual_season_id:7,display_name:'Legacy player',transaction_type:'transfer',fee:0}],
        leagueFinishes:[],changes:[],backups:[],references:{teams:[],competitions:[],leagues:[]}});
    await render;
    assert.match(page.innerHTML,/Legacy player/);
    assert.match(page.innerHTML,/data-manual-edit="transaction"/);
    assert.match(page.innerHTML,/data-manual-new="transaction"/);
    const shell=fs.readFileSync(path.join(root,'../atlas/static/index.html'),'utf8');
    assert.match(shell,/<details id="dataNavigation"[\s\S]*data-route="manual-data"[\s\S]*<\/details>/);
});

test("returning to the original snapshot still discards both earlier Commission requests", async () => {
    const {page, requests, run} = app();
    run('state.route = "commission"; technicalCommission = data => data.managed_team_name;');
    const first = run("render()");
    const middle = run("state.snapshotId = 119; render()");
    const last = run("state.snapshotId = 113; render()");
    assert.deepEqual(requests.map(item => item.path), [113, 119, 113].map(id => `/api/careers/1/commission?snapshot_id=${id}`));
    requests[2].resolve({snapshot_id: 113, career_date: "2026-03-20", selectedSeasonIndex: 0, managed_team_name: "Plymouth"});
    await new Promise(resolve => setImmediate(resolve));
    assert.match(requests[3].path, /report-cache\?snapshot_id=113&mode=team_identity$/);
    requests[3].resolve({state: "missing"});
    await last;
    assert.match(page.innerHTML, /Snapshot #113/);
    assert.match(page.innerHTML, /Plymouth/);
    const displayed = page.innerHTML;
    requests[1].reject(new Error("late failure"));
    requests[0].resolve({snapshot_id: 113, managed_team_name: "superseded"});
    await Promise.all([first, middle]);
    assert.equal(page.innerHTML, displayed);
    assert.equal(requests.length, 4);
});

test("a slower snapshot list cannot replace the new career's list or clock", async () => {
    const {requests, run} = app();
    const first = run("loadSnapshots()");
    const next = run("state.careerId = 2; loadSnapshots()");
    requests[2].resolve([{id: 200}]);
    requests[3].resolve({snapshotId: 200});
    await next;
    requests[0].resolve([{id: 119}]);
    requests[1].resolve({snapshotId: 119});
    await first;
    assert.equal(run("state.snapshotId"), 200);
    assert.equal(run("state.careerClock.snapshotId"), 200);
});

test("the temporal report picker changes the snapshot used by the next match and Commission", async () => {
    const {page, requests, run} = app();
    const picker = {value: "113"};
    page.querySelector = selector => selector === "[data-temporal-snapshot]" ? picker : null;
    run(`state.snapshotId = 119; state.route = "season-report";
        state.snapshots[0].career_date = "2026-03-20"; state.snapshots[1].career_date = "2026-03-29";
        closeSearch = updateSystemUi = setActiveNav = renderBreadcrumbs = () => {};`);
    const original = run("render()");
    picker.onchange();
    assert.equal(run("snapshotSelect.value"), "113");
    assert.match(requests[1].path, /sporting-reports\?season_index=0&snapshot_id=113&/);
    run('navigate("match", {id: 1707}); navigate("commission");');
    assert.equal(requests[2].path, "/api/snapshots/113/matches/1707");
    assert.equal(requests[3].path, "/api/careers/1/commission?snapshot_id=113");
    requests[0].resolve({months: []});
    await original;
    assert.equal(run("state.careerId"), 1);
    assert.equal(run("state.snapshotId"), 113);
});

test("a rotation fixture retains its observation and a different cutoff discards that reference", () => {
    const {requests, run} = app();
    run(`state.snapshots[0].import_sequence = 112; state.snapshots[1].import_sequence = 118;
        state.snapshotId = 119; state.route = "match";
        state.routeData = {id: 1707, cutoffSnapshotId: 119, observationSnapshotId: 113};
        void render();`);
    assert.equal(requests[0].path, "/api/snapshots/113/matches/1707");
    assert.equal(run("state.snapshotId"), 119);
    run("state.routeData.cutoffSnapshotId = 113; void render();");
    assert.equal(requests[1].path, "/api/snapshots/119/matches/1707");
});

test("back and forward recover the report, match team, open appearance and point of return", async () => {
    const {page, run} = app();
    const fixtures = {dataset: {historyDetail: "fixtures"}, open: true};
    const appearance = {dataset: {historyDetail: "appearance-23"}, open: true};
    const target = {focus() { this.focused = true; }};
    let activeTeam = "primary";
    let viewed = [];
    page.querySelectorAll = selector => {
        if (selector.includes("[data-match=") || selector.includes("[data-player=")) return [target];
        return selector.endsWith("[open]") ? viewed.filter(item => item.open) : viewed;
    };
    page.querySelector = selector => {
        if (selector === "[data-match-performance-team].active") return {dataset: {matchPerformanceTeam: activeTeam}};
        if (selector === '[data-match-performance-team="secondary"]') return {click: () => { activeTeam = "secondary"; }};
        if (selector === '[data-match="17"]' || selector === '[data-match-performance-panel="secondary"] [data-player="23"]') return target;
        return null;
    };
    run(`const CSS = {escape: value => value};
        closeSearch = updateSystemUi = setActiveNav = renderBreadcrumbs = () => {};
        renderSeasonReport = renderPlayer = renderMatch = async () => {};
        state.snapshotId = 119; navigate("season-report");`);
    const settled = () => new Promise(resolve => setImmediate(resolve));
    await settled();
    page.scrollTop = 620;
    viewed = [fixtures];
    run(`temporalContext = {key:"1:119", selection:{mode:"month",month:"2026-03"},search:"sorinola"};
        navigate("match", {id:17}, true, {dataset:{match:"17"}, closest:()=>null});`);
    await settled();
    activeTeam = "secondary";
    page.scrollTop = 387;
    viewed = [appearance];
    run(`navigate("player", {id:23,tab:"overview"}, true, {dataset:{player:"23"},
        closest:()=>({dataset:{matchPerformancePanel:"secondary"}})});`);
    await settled();
    run('selectSnapshot(113);');
    await settled();
    run(`temporalContext = null; state.seasonReportTab = "squad"; goHistory(-1);`);
    appearance.open = false;
    activeTeam = "primary";
    await settled();
    assert.equal(run("state.snapshotId"), 119);
    assert.equal(run("state.routeData.id"), 17);
    assert.equal(page.scrollTop, 387);
    assert.equal(activeTeam, "secondary");
    assert.equal(appearance.open, true);
    assert.equal(target.focused, true);

    run("goHistory(-1)");
    target.focused = false;
    fixtures.open = false;
    viewed = [fixtures];
    await settled();
    assert.equal(run("state.seasonReportTab"), "temporal");
    assert.equal(run("temporalContext.selection.month"), "2026-03");
    assert.equal(run("temporalContext.search"), "sorinola");
    assert.equal(fixtures.open, true);
    assert.equal(target.focused, true);
    assert.equal(page.scrollTop, 620);
    run("goHistory(1)");
    await settled();
    run("goHistory(1)");
    await settled();
    assert.equal(run("state.snapshotId"), 113);
    assert.equal(run("state.routeData.id"), 23);
});


function coverageAuditFixture() {
    return {careerId:1,snapshotId:113,careerDate:"2026-04-13",fixtureCount:2,
        evidenceStates:{complete:1,partial:0,unlinked:0,absent:1},differences:[],
        consumers:{match:{fixtureIds:[4,5],metrics:[{indicatorId:"detail.shots",source:"matchstats",
            coveredMatches:1,totalMatches:2,zeroFixtureIds:[4],denominator:{kind:"covered_fixtures",value:1}}]}}};
}

function captureDiagnosticFixture() {
    return {version:"atlas-capture-diagnostics-v1",careerId:1,snapshotId:113,careerDate:"2026-04-13",
        fixtureCount:1,evidenceStates:{absent:1},fixtures:[{fixtureId:4,date:"2026-04-01",homeTeamName:"Club",awayTeamName:"Rival",
            state:"absent",source:{},basicResult:{homeScore:0,awayScore:null},
            recordedPerformances:{recorded_rows:1,rows_with_minutes:1,rows_with_rating:0}}],
        operational:{asOfSnapshot:false,exports:[{exportId:3,state:"pending",captureId:"<untrusted>",scope:"workspace_unassigned",
            participantRows:0,teamRows:2,includedDetailedAtCutoff:false}],failures:[]}};
}
function captureDiagnosticHarness() {
    const h=app(), button={disabled:false}, download={};
    const output={innerHTML:"",textContent:"",isConnected:true,querySelector:()=>download};
    h.page.insertAdjacentHTML=()=>{};
    h.page.querySelector=selector=>selector==="[data-capture-diagnostics]"?button:output;
    h.run('let diagnosticCurrent=true;bindPlayerAndMatchLinks=()=>{};downloadText=(...args)=>globalThis.captureDownloaded=args;bindCaptureDiagnostics(content,()=>diagnosticCurrent,1,113)');
    return {...h,button,output,download};
}
test("capture diagnostic retains score zero, missing score and explicit operational scope in three languages", () => {
    for (const [language,scope,pending] of [["pt-BR","operacionais e atuais","Vínculo pendente"],
        ["en-GB","current operational records","Link pending"],["es-ES","registros operativos actuales","Vínculo pendiente"]]) {
        const {run}=app();run(`state.status={settings:{language:${JSON.stringify(language)}}}`);
        const markup=run(`captureDiagnosticsMarkup(${JSON.stringify(captureDiagnosticFixture())})`);
        assert.ok(markup.includes(scope));assert.ok(markup.includes(pending));
        assert.match(markup,/<td>0 : –<\/td>/);
        assert.match(markup,/<td>1 · 1 · 0<\/td>/);
        assert.match(markup,/&lt;untrusted&gt;/);assert.doesNotMatch(markup,/<untrusted>/);
        if (language === "pt-BR") {
            assert.match(markup,/Registros · com minutos · com nota/);
            assert.match(markup.split('<h3>Pacotes operacionais atuais</h3>')[1],/Situação atual/);
        }
    }
});
test("capture diagnostic is on demand and exports only the captured career cutoff", async () => {
    const h=captureDiagnosticHarness();
    assert.equal(h.requests.length,0);
    const pending=h.button.onclick();
    assert.equal(h.button.disabled,true);
    assert.equal(h.requests[0].path,'/api/careers/1/capture-diagnostics?snapshot_id=113');
    h.requests[0].resolve(captureDiagnosticFixture());await pending;
    assert.equal(h.button.disabled,false);
    h.download.onclick();
    const [name,body]=h.run('captureDownloaded');
    assert.equal(name,'atlas-capturas-1-snapshot-113.json');
    assert.equal(JSON.parse(body).fixtures[0].basicResult.awayScore,null);
});
test("capture diagnostic discards delayed responses and errors after navigation", async () => {
    for (const failure of [false,true]) {
        const h=captureDiagnosticHarness(), pending=h.button.onclick();
        h.run('diagnosticCurrent=false;state.snapshotId=119');h.output.innerHTML='new view';
        if(failure)h.requests[0].reject(new Error('late'));else h.requests[0].resolve(captureDiagnosticFixture());
        await pending;assert.equal(h.output.innerHTML,'new view');
    }
});
test("capture diagnostic rejects another cutoff and retries without changing selection", async () => {
    const h=captureDiagnosticHarness();let pending=h.button.onclick();
    h.requests[0].resolve({...captureDiagnosticFixture(),snapshotId:119});await pending;
    assert.match(h.output.innerHTML,/Resposta de outro corte descartada/);
    pending=h.button.onclick();h.requests[1].resolve(captureDiagnosticFixture());await pending;
    assert.match(h.output.innerHTML,/Cobertura no corte selecionado/);
    assert.equal(h.requests[1].path,h.requests[0].path);
});
function coverageAuditHarness() {
    const harness=app();
    const download={};
    const button={disabled:false};
    const output={innerHTML:"",textContent:"",isConnected:true,querySelector:()=>download};
    harness.page.insertAdjacentHTML=()=>{};
    harness.page.querySelector=selector=>selector==="[data-coverage-audit]"?button:output;
    harness.run('let auditIsCurrent=true; downloadText=(...args)=>globalThis.auditDownloaded=args; bindSnapshotCoverageAudit(content,()=>auditIsCurrent,1,113);');
    return {...harness,button,output,download};
}
test("coverage audit is on demand, keeps its cutoff, zero sample and JSON download", async () => {
    const h=coverageAuditHarness();
    assert.equal(h.requests.length,0);
    const pending=h.button.onclick();
    assert.equal(h.button.disabled,true);
    assert.equal(h.requests[0].path,"/api/careers/1/coverage-audit?snapshot_id=113");
    h.requests[0].resolve(coverageAuditFixture());
    await pending;
    assert.equal(h.button.disabled,false);
    assert.match(h.output.innerHTML,/Amostras comparáveis coincidem/);
    assert.match(h.output.innerHTML,/<td>1\/2<\/td><td>1<\/td>/);
    h.download.onclick();
    const [file,content]=h.run('auditDownloaded');
    assert.equal(file,"atlas-cobertura-1-snapshot-113.json");
    assert.deepEqual(JSON.parse(content).consumers.match.metrics[0].zeroFixtureIds,[4]);
});
for (const failure of [false,true]) {
    test(`coverage audit ignores a late ${failure?"error":"response"} after navigation`, async () => {
        const h=coverageAuditHarness();
        const pending=h.button.onclick();
        h.run('auditIsCurrent=false; state.snapshotId=119;');
        h.output.innerHTML="new view";
        if(failure) h.requests[0].reject(new Error("late")); else h.requests[0].resolve(coverageAuditFixture());
        await pending;
        assert.equal(h.output.innerHTML,"new view");
    });
}
test("coverage audit rejects another cutoff and allows retry after failure", async () => {
    const h=coverageAuditHarness();
    let pending=h.button.onclick();
    h.requests[0].resolve({...coverageAuditFixture(),snapshotId:119});
    await pending;
    assert.match(h.output.innerHTML,/Resposta de outro corte descartada/);
    pending=h.button.onclick();
    h.requests[1].resolve(coverageAuditFixture());
    await pending;
    assert.match(h.output.innerHTML,/Amostras comparáveis coincidem/);
});


test("FUT-02 sector samples stay visible below qualification without publishing estimates", () => {
    for (const [language,title,below] of [['pt-BR','Setores defensivos','Abaixo do limiar'],
        ['en-GB','Defensive sectors','Sample below threshold'],['es-ES','Sectores defensivos','Bajo el umbral']]) {
        const {run}=app();run(`state.status={settings:{language:${JSON.stringify(language)}}}`);
        const sector={sector:'centre_back',playerCount:4,qualified:false,qualificationMinutes:270,qualificationFixtures:3,
            estimatedContext:{sample:{xga:{fixtures:1,minutes:182}},metrics:{xgaPer90Estimated:99}}};
        const data={available:true,coverage:{linkedFixtures:1},sectors:[sector],players:[],pairs:[],sectorPanelAvailable:false};
        let markup=run(`defenseContextView(${JSON.stringify(data)})`);
        assert.ok(markup.includes(title));assert.ok(markup.includes(below));
        assert.match(markup,/<td class="num">182<\/td>/);assert.doesNotMatch(markup,/99[,.]00/);
        sector.estimatedContext.sample.xga={fixtures:3,minutes:270};
        markup=run(`defenseContextView(${JSON.stringify(data)})`);
        assert.match(markup,/&lt; 270/);assert.doesNotMatch(markup,/99[,.]00/);
        sector.qualified=true;data.sectorPanelAvailable=true;
        sector.estimatedContext.metrics.xgaPer90Estimated=0;
        markup=run(`defenseContextView(${JSON.stringify(data)})`);
        assert.match(markup,/<td class="num">0[,.]00<\/td>/);
    }
});

test("FUT-02 rotation differences require three groups and metric-specific observations", () => {
    const {run}=app();
    run('state.status={settings:{language:"pt-BR"}}');
    const metric=average=>({average,coveredMatches:3,groupMatches:3});
    const keys=['goalsFor','goalsAgainst','npkXgFor','npkXgAgainst','shotsFor','shotsAgainst','npkXgBalance','shotsBalance','possessionPct'];
    const group=value=>({matches:3,opponentOverallGapAverage:null,opponentGapCoveredMatches:0,
        metrics:Object.fromEntries(keys.map(key=>[key,metric(value)]))});
    const data={comparisonEligible:false,groups:{continued:group(2),changed:group(1)},matches:[],coverage:{},definition:{},
        possessionShare:{averagePct:null,coveredMatches:0,totalMatches:0,status:'unavailable'}};
    let markup=run(`rotationAnalysisView(${JSON.stringify(data)})`);
    let difference=markup.split('Diferença (mantidos − alterados)')[1].split('</tr>')[0];
    assert.doesNotMatch(difference,/>1,00</);assert.match(markup,/Amostra insuficiente/);
    data.comparisonEligible=true;
    data.groups.continued.metrics.npkXgFor.coveredMatches=1;
    markup=run(`rotationAnalysisView(${JSON.stringify(data)})`);
    difference=markup.split('Diferença (mantidos − alterados)')[1].split('</tr>')[0];
    assert.match(difference,/>1,00</);assert.match(difference,/>N\/D</);
    assert.match(markup,/\(1\/3\)/);assert.match(markup,/não demonstra efeito causal/);
});

test("FUT-02 goalkeeper report explains overall appearances and context records in three languages", () => {
    for (const [language,total,context] of [['pt-BR','3 atuações no período','2 têm registros'],
        ['en-GB','3 appearances in the period','2 have records'],['es-ES','3 actuaciones del período','2 tienen registros']]) {
        const {run}=app();run(`state.status={settings:{language:${JSON.stringify(language)}}}`);
        const stats={sample:{appearances:2,saveRate:1,savesPer90:2,goalsConceded:2,goalsPrevented:0},
            saveRatePct:0,savesPer90:0,goalsConcededPer90:1,goalsPrevented:null,goalsPreventedPer90:null};
        const markup=run(`reportGoalkeeperMarkup(${JSON.stringify(stats)},3)`);
        assert.ok(markup.includes(total));assert.ok(markup.includes(context));
        assert.match(markup,/0[,.]00 % <small>\(1\/3\)/);
        assert.doesNotMatch(markup,/xGA − GA<\/span>/);
        delete stats.sample.appearances;
        const legacy=run(`reportGoalkeeperMarkup(${JSON.stringify(stats)},3)`);
        assert.ok(!legacy.includes(context));assert.doesNotMatch(legacy,/undefined|NaN/);
    }
});

test("FUT-01 calendar labels distinguish scheduled games, completed games and missing past results", () => {
    for (const [language,scheduled,completed,pending,scope] of [
        ['pt-BR','Agendado','Concluído','Resultado indisponível no corte','não projetam jogos'],
        ['en-GB','Scheduled','Completed','Result unavailable at this cutoff','do not project unplayed games'],
        ['es-ES','Programado','Finalizado','Resultado no disponible en este corte','no proyectan partidos']]) {
        const {run}=app();run(`state.status={settings:{language:${JSON.stringify(language)}}}`);
        const previous={fixture_id:1,date:'2026-04-18',competition_name:'League',home_team_name:'A',away_team_name:'B',is_completed:0};
        const following={...previous,fixture_id:2,date:'2026-04-25',is_completed:1};
        const data={snapshot:{career_date:'2026-03-29'},match:{competition_name:'League'},preMatch:{
            selectionContext:{previous_fixture:previous,following_fixture:following,
                days_since_previous_game:3,days_until_following_game:4},suggestedLineup:null}};
        let markup=run(`previewMatchContext(${JSON.stringify(data)},120,"A","B")`);
        assert.ok(markup.includes(scheduled));assert.ok(markup.includes(completed));
        data.preMatch.selectionContext.previous_fixture.date='2026-03-28';
        markup=run(`previewMatchContext(${JSON.stringify(data)},120,"A","B")`);
        assert.ok(markup.includes(pending));
        const lineup=run('suggestedLineupMarkup({shape:"4-3-3",approach:"rotation",players:[]},{})');
        assert.ok(lineup.includes(scope));
    }
});

test("DAD-03 families distinguish CAM from ST and preserve original monthly positions", () => {
    for (const [language,mid,attack,unknown] of [["pt-BR","Meia ofensivo","Centroavante","Posição desconhecida"],["en-GB","Attacking midfield","Striker","Unknown position"],["es-ES","Mediapunta","Delantero centro","Posición desconocida"]]) {
        const {run}=app();run(`state.status={settings:{language:${JSON.stringify(language)}}}`);
        const data=comparisonFixture();
        Object.assign(data.players[0],{registered_position:"CAM",positionFamily:"attacking_midfield"});
        Object.assign(data.players[1],{registered_position:"ST",positionFamily:"striker"});
        const markup=run(`comparisonResults(${JSON.stringify(data)},"League")`);
        assert.ok(markup.includes(mid)); assert.ok(markup.includes(attack));
        assert.equal(run('positionFamilyText("unknown")'),unknown);
        const player={playerEaId:7,name:"Player",category:"profissional",position:"LAM",positionFamily:"attacking_midfield",minutes:90,matchesWithMinutes:1,matchesWithRating:1,averageRating:7};
        const report={months:[{month:"2026-03",players:[player]},{month:"2026-04",players:[{...player,position:"ST",positionFamily:"striker"}]}]};
        const history=run(`temporalSquad(${JSON.stringify(report)})`);
        assert.ok(history.includes("LAM")); assert.ok(history.includes(mid)); assert.ok(history.includes(attack));
    }
});

for (const [language, scores, partial, ties] of [
    ['pt-BR','Placares válidos','as posições ficam indisponíveis','A ordem de exibição não define posição'],
    ['en-GB','Valid scores','positions are unavailable','Display order does not determine position'],
    ['es-ES','Marcadores válidos','las posiciones no están disponibles','El orden visual no determina la posición'],
]) {
    test(`FUT-04 competition shows partial results and unknown ranks in ${language}`, async () => {
        const {run,page,requests}=app();
        run(`state.status={settings:{language:${JSON.stringify(language)}}};state.routeData={id:827};
            competitionGroups=()=>({html:""});bindCompetitionGroups=()=>{};`);
        const task=run('renderCompetition(()=>true)');
        assert.equal(requests[0].path,'/api/snapshots/113/competitions/827');
        const before=run('state.snapshotId');
        requests[0].resolve({snapshot:{career_date:'2026-01-01'},competition:{competition_name:'League',competition_object_id:827},
            identity:{},format:{type:'league',hasTable:true},summary:{participant_count:2,fixture_count:3,completed:3,upcoming:0,group_count:1},
            fixtureGroups:[],participants:[],progress:[],topScorers:[],topAssists:[],topRatings:[],ratingMinimumAppearances:3,
            standingsCoverage:{completedFixtures:3,eligibleCompletedFixtures:2,excludedCompletedFixtures:1,unresolvedTieTeams:2},
            standings:[{team_id:1,team_name:'<Club>',position:null,display_order:1,played:1,won:0,drawn:1,lost:0,
                        goals_for:0,goals_against:0,goal_difference:0,points:1}]});
        await task;
        for(const label of [scores,partial,ties,'2/3']) assert.ok(page.innerHTML.includes(label),label);
        assert.match(page.innerHTML,/data-standings-coverage/);
        assert.match(page.innerHTML,/<td class="center"><b>–<\/b><\/td>/);
        assert.match(page.innerHTML,/<td class="num">0:0<\/td>/);
        assert.ok(page.innerHTML.includes('&lt;Club&gt;'));
        assert.equal(run('state.snapshotId'),before);
    });
}

test("competition details put squad averages at the top and show the ranking below the standings", async () => {
    const overview = {
        registeredLeague:true,
        averages:{weeklyPayroll:{value:15700,clubCount:1},averageOverall:{value:72.5,clubCount:2},
            marketValue:{value:2400000,clubCount:2},averageAge:{value:23.5,clubCount:2}},
        clubs:[
            {teamId:7,teamName:"<Leader>",weeklyPayroll:15700,payrollCount:2,estimatedWageCount:2,
                averageOverall:75.5,overallCount:2,marketValue:2700000,marketCount:2,averageAge:23,ageCount:2,playerCount:2},
            {teamId:8,teamName:"Partial",weeklyPayroll:1000,payrollCount:1,estimatedWageCount:0,
                averageOverall:69.5,overallCount:2,marketValue:2100000,marketCount:2,averageAge:24,ageCount:2,playerCount:2},
        ],
    };
    for (const world of [false,true]) {
        const {run,page,requests}=app();
        run('state.status={settings:{language:"pt-BR"}};state.routeData={id:13};competitionGroups=()=>({html:""});bindCompetitionGroups=()=>{};');
        const task=run(world ? "renderWorldCompetition(()=>true)" : "renderCompetition(()=>true)");
        const identity = {logo:{url:"/crest.png"}};
        const payload = world ? {leagueEaId:13,leagueName:"League",items:[{team_ea_id:7,team_name:"Club",identity}],calendar:{}}
            : {snapshot:{career_date:"2026-01-01"},competition:{competition_name:"League",competition_object_id:13},
                format:{type:"league",hasTable:true},summary:{},fixtureGroups:[],participants:[],progress:[],
                standings:[{team_id:7,team_name:"Club",identity}]};
        requests[0].resolve({...payload,squadOverview:overview});
        await task;
        for (const label of ["Folha semanal média","GER médio dos elencos","Idade média dos elencos","Ranking de elencos"]) {
            assert.ok(page.innerHTML.includes(label),label);
        }
        assert.match(page.innerHTML,/1\/2 clubes na média/);
        assert.match(page.innerHTML,/data-sort="15700"/);
        assert.match(page.innerHTML,/data-sort="75.5"/);
        assert.match(page.innerHTML,/data-sort="2700000"/);
        assert.match(page.innerHTML,/<small>\(1\/2\)<\/small>/);
        assert.ok(page.innerHTML.indexOf("&lt;Leader&gt;") < page.innerHTML.indexOf(">Partial<"));
        const main = page.innerHTML.indexOf("split-65");
        const ranking = page.innerHTML.indexOf('data-competition-squad-ranking');
        assert.ok(page.innerHTML.indexOf("Folha semanal média") < main);
        assert.ok(main < ranking && ranking < page.innerHTML.indexOf("<aside"));
        const standingsTitle = world ? run("worldLabels().table") : "Reconstructed table";
        assert.ok(page.innerHTML.indexOf(`<h2>${standingsTitle}</h2>`) < ranking);
        if (!world) assert.ok(page.innerHTML.indexOf('data-competition-tab="results"') < ranking);
        const rankingMarkup = page.innerHTML.slice(ranking, page.innerHTML.indexOf("</section>", ranking));
        assert.match(rankingMarkup, /<header class="card-header"><div><h2>Ranking de elencos<\/h2>/);
        assert.match(rankingMarkup, /<table [^>]*class="data-table sortable-table/);
        assert.match(rankingMarkup, /src="\/crest\.png"/);
        assert.doesNotMatch(rankingMarkup, /<details\b/);
    }
});

test('FUT-04 standings coverage keeps legacy and malformed metadata unknown',()=>{
    const {run}=app();
    for(const value of [null,{}, {completedFixtures:3,eligibleCompletedFixtures:3,excludedCompletedFixtures:1,unresolvedTieTeams:0},
                       {completedFixtures:'3',eligibleCompletedFixtures:2,excludedCompletedFixtures:1,unresolvedTieTeams:0}]) {
        assert.equal(run(`standingsCoverageMarkup(${JSON.stringify(value)})`),'');
    }
});

for (const [language, label, mismatch, unknown] of [
    ['pt-BR','Clubes na tabela/cadastro do corte','têm participantes diferentes','Não foi possível conferir os participantes'],
    ['en-GB','Clubs in table/cutoff registry','contain different participants','Participants could not be checked'],
    ['es-ES','Clubes en tabla/registro del corte','contienen participantes diferentes','No se pudieron comprobar los participantes'],
]) {
    test(`FUT-04 participant coverage separates registered scope and unavailable ranks in ${language}`, () => {
        const {run}=app();run(`state.status={settings:{language:${JSON.stringify(language)}}}`);
        const coverage={completedFixtures:1,eligibleCompletedFixtures:1,excludedCompletedFixtures:0,unresolvedTieTeams:0};
        const population={source:'captured_league_registry',status:'matched_registry',registeredTeams:4,tableTeams:4,
            missingTeamIds:[],unexpectedTeamIds:[]};
        const render=participants=>run(`standingsCoverageMarkup(${JSON.stringify({...coverage,participants})})`);
        assert.ok(render(population).includes(`${label}: 4/4.`));
        const partial=render({...population,status:'registry_mismatch',tableTeams:2,missingTeamIds:[3,4]});
        assert.ok(partial.includes(`${label}: 2/4.`));assert.ok(partial.includes(mismatch));
        const extra=render({...population,status:'registry_mismatch',tableTeams:6,unexpectedTeamIds:[5,6]});
        assert.ok(extra.includes(`${label}: 6/4.`));assert.ok(extra.includes(mismatch));
        assert.ok(render({...population,status:'unavailable',registeredTeams:null}).includes(unknown));
        for(const invalid of [undefined,{}, {...population,source:'unknown'}, {...population,tableTeams:'4'},
            {...population,registeredTeams:0}, {...population,missingTeamIds:[1]},
            {...population,status:'registry_mismatch',tableTeams:3,missingTeamIds:[1,1]}]) {
            const html=render(invalid);
            assert.ok(!html.includes(label));assert.ok(!html.includes(mismatch));assert.ok(!html.includes(unknown));
        }
    });
}

test('FUT-04 empty results differ from known zero scores and unresolved ties',()=>{
    const {run}=app();run('state.status={settings:{language:"pt-BR"}}');
    const empty=run('standingsCoverageMarkup({completedFixtures:0,eligibleCompletedFixtures:0,excludedCompletedFixtures:0,unresolvedTieTeams:0})');
    assert.match(empty,/Ainda não há resultados concluídos/);assert.doesNotMatch(empty,/Placares válidos/);
    const tied=run('standingsCoverageMarkup({completedFixtures:2,eligibleCompletedFixtures:2,excludedCompletedFixtures:0,unresolvedTieTeams:4})');
    assert.match(tied,/2\/2/);assert.match(tied,/desempate confirmado/);
    assert.doesNotMatch(tied,/placar ou equipes sem validação/);
});

for (const [language, label, zeros] of [
    ['pt-BR', 'Clubes do calendário ainda sem resultados válidos', 'Os zeros representam somente'],
    ['en-GB', 'Calendar clubs with no valid results yet', 'Zero totals represent only'],
    ['es-ES', 'Clubes del calendario sin resultados válidos todavía', 'Los ceros representan solo'],
]) {
    test(`FUT-04 explains calendar clubs without results in ${language}`, () => {
        const {run}=app(); run(`state.status={settings:{language:${JSON.stringify(language)}}}`);
        const metadata={completedFixtures:0,eligibleCompletedFixtures:0,excludedCompletedFixtures:0,unresolvedTieTeams:3};
        const render = count => run(`standingsCoverageMarkup(${JSON.stringify({...metadata, teamsWithoutResults:count})})`);
        const markup=render(3);
        assert.ok(markup.includes(`${label}: 3.`)); assert.ok(markup.includes(zeros));
        for (const count of [undefined, null, 0, '3', -1, 1.5]) assert.ok(!render(count).includes(label));
    });
}

for (const [language, calendar, matchday, round, stage, note, count] of [
    ['pt-BR','Grupo do calendário','Rodada','Rodada','Código de fase','não comprovam a rodada ou a fase oficial','agrupamentos do calendário'],
    ['en-GB','Calendar group','Matchday','Round','Stage code','do not establish the official round or phase','calendar groups'],
    ['es-ES','Grupo del calendario','Jornada','Ronda','Código de fase','no confirman la jornada o la fase oficial','agrupaciones del calendario'],
]) {
    test(`FUT-04 calendar codes and explicit rounds have separate labels in ${language}`, async () => {
        const {run,page,requests}=app();
        run(`state.status={settings:{language:${JSON.stringify(language)}}};state.routeData={id:827};
            competitionFixtureTable=fixtures=>'<div data-fixture-ids="'+fixtures.map(f=>f.fixture_id).join(',')+'"></div>';
            bindCompetitionGroups=()=>{};`);
        for (const [source, expected] of [['match_group_id',calendar],['matchday',matchday],['round',round],['stage_id',stage],['mixed',calendar]]) {
            assert.equal(run(`competitionGroupLabel({key:'group-0',source:${JSON.stringify(source)},value:0,label:'Spieltag / Runde 0'})`),`${expected} 0`);
        }
        const task=run('renderCompetition(()=>true)');
        requests[0].resolve({snapshot:{career_date:'2026-06-28'},competition:{competition_name:'League',competition_object_id:827},
            identity:{},format:{type:language==='pt-BR'?'league':language==='en-GB'?'knockout':'hybrid',hasTable:false},summary:{participant_count:2,fixture_count:1,completed:1,upcoming:0,group_count:1},
            fixtureGroups:[{key:'group-0',source:'match_group_id',value:0,label:'Calendar group 0',fixtures:[{fixture_id:10,is_completed:1}]}],
            participants:[],progress:[],topScorers:[],topAssists:[],topRatings:[],ratingMinimumAppearances:3,standings:[]});
        await task;
        for (const label of [calendar+' 0',note,'1 '+count]) assert.ok(page.innerHTML.includes(label),label);
        assert.match(page.innerHTML,/data-calendar-grouping-note/);
        assert.doesNotMatch(page.innerHTML,/Spieltag|matchdays \/ rounds|Grouped by rounds/);
        assert.match(page.innerHTML,/data-fixture-ids="10"/);
        assert.equal(run('state.snapshotId'),113);
    });
}

test('FUT-04 legacy and malformed group metadata cannot invent an official round',()=>{
    const {run}=app();run('state.status={settings:{language:"en-GB"}}');
    for(const metadata of [{},{source:'round',value:'3'},{source:'round',value:3.5},{source:'round',value:4},{source:'round',value:true}]) {
        assert.equal(run(`competitionGroupLabel(${JSON.stringify({key:'group-3',label:'Spieltag / Runde 3',...metadata})})`),'Calendar group 3');
    }
    assert.equal(run(`competitionGroupLabel({key:'date-2026-07-05',label:'Matchday 9'})`),run(`dateText('2026-07-05')`));
    assert.equal(run(`competitionGroupLabel({key:'date-No date'})`),'Date not recorded');
    assert.equal(run(`competitionGroupLabel({label:'<img src=x onerror=alert(1)>'})`),'Unidentified group');
});

test('FUT-04 result and schedule groups retain order, default expansion and lazy fixtures',()=>{
    const {run}=app();
    run(`state.status={settings:{language:'en-GB'}};
        const renderedFixtureIds=[];competitionFixtureTable=rows=>{renderedFixtureIds.push(rows.map(r=>r.fixture_id));return '<table></table>'};
        const calendarGroups=[
            {key:'group-0',source:'match_group_id',value:0,fixtures:[{fixture_id:10,is_completed:1},{fixture_id:11,is_completed:0}]},
            {key:'group-1',source:'match_group_id',value:1,fixtures:[{fixture_id:12,is_completed:1},{fixture_id:13,is_completed:0}]}
        ]; const originalGroups=JSON.stringify(calendarGroups);`);
    const results=run('competitionGroups(calendarGroups,"results")');
    assert.deepEqual(JSON.parse(JSON.stringify(results.groups)).map(g=>g.fixtures.map(f=>f.fixture_id)),[[10],[12]]);
    assert.match(results.html,/data-fixture-group="0" >/);
    assert.match(results.html,/data-fixture-group="1" open/);
    assert.match(results.html,/data-loaded="0"/);
    const schedule=run('competitionGroups(calendarGroups,"schedule")');
    assert.deepEqual(JSON.parse(JSON.stringify(schedule.groups)).map(g=>g.fixtures.map(f=>f.fixture_id)),[[11],[13]]);
    assert.match(schedule.html,/data-fixture-group="0" open/);
    assert.match(schedule.html,/data-fixture-group="1" >/);
    assert.equal(run('JSON.stringify(renderedFixtureIds)'),'[[12],[11]]');
    assert.equal(run('JSON.stringify(calendarGroups)'),run('originalGroups'));
});


for (const [language, captured, estimate, rated] of [
    ['pt-BR','Capturado','Estimativa Atlas','jogos com nota'],
    ['en-GB','Captured','Atlas estimate','rated appearances'],
    ['es-ES','Capturado','Estimación Atlas','partidos con nota'],
]) {
    test(`FUT-04 leaders keep each represented club and its source in ${language}`,()=>{
        const {run}=app();run(`state.status={settings:{language:${JSON.stringify(language)}}}`);
        const player={player_ea_id:101,display_name:'Player',represented_team_ea_id:null,appearances:11,
            average_rating:7.45,ratedAppearances:8,representedTeams:[
                {team_ea_id:100,team_name:'Old <Club>',source:'fc26'},
                {team_ea_id:200,team_name:'Current',source:'atlas_simulation'}]};
        const markup=run(`leaderList(${JSON.stringify([player])},'Avg rating',p=>num(p.average_rating,2))`);
        assert.match(markup,/data-club="100"/);assert.match(markup,/data-club="200"/);
        assert.ok(markup.includes(captured));assert.ok(markup.includes(estimate));
        assert.ok(markup.includes(`8 ${rated}`));assert.match(markup,/Old &lt;Club&gt;/);
        assert.doesNotMatch(markup,/data-club="(?:0|NaN)"/);
        const legacy=run(`leaderList([{player_ea_id:1,display_name:'Legacy',represented_team_ea_id:100,represented_team_name:'Old',appearances:2,goals:1}],'Goals',p=>num(p.goals))`);
        assert.match(legacy,/data-club="100"/);assert.ok(!legacy.includes(captured));
    });
}


for (const [language,note,empty,appearances] of [
    ['pt-BR','Totais disponíveis; jogadores com zero jogos registrados não entram.','Sem estatísticas elegíveis para esta lista.','jogos'],
    ['en-GB','Available totals; players with zero recorded appearances are excluded.','No eligible statistics for this list.','appearances'],
    ['es-ES','Totales disponibles; se excluyen jugadores con cero partidos registrados.','Sin estadísticas elegibles para esta lista.','partidos'],
]) {
    test(`UX-02 leader counters explain eligibility and preserve zero and unknown appearances in ${language}`,()=>{
        const {run}=app();run(`state.status={settings:{language:${JSON.stringify(language)}}}`);
        for (const metric of ['Goals','Assists']) {
            const absent=run(`leaderList([],${JSON.stringify(metric)},p=>num(p.goals))`);
            assert.ok(absent.includes(note));assert.ok(absent.includes(empty));
            assert.doesNotMatch(absent,/leader-rank/);
            const zero=run(`leaderList([{player_ea_id:101,display_name:'Known zero',appearances:null,goals:0,assists:0}],${JSON.stringify(metric)},p=>num(p[${JSON.stringify(metric==='Goals'?'goals':'assists')}]))`);
            assert.match(zero,/<strong>0<\/strong>/);assert.ok(zero.includes(`– ${appearances}`));
            assert.doesNotMatch(zero,new RegExp(` · 0 ${appearances}`));
        }
        assert.ok(!run(`leaderList([],'Avg rating',p=>num(p.average_rating))`).includes(note));
    });
}

for (const [language,captured,estimated,noDate,ambiguous,unknown] of [
    ['pt-BR','Tabela capturada FC26','Tabela estimada Atlas','Data de atualização indisponível','competição capturada está ambígua','Origem da tabela indisponível'],
    ['en-GB','Captured FC26 table','Atlas estimated table','Update date unavailable','captured competition is ambiguous','Table source unavailable'],
    ['es-ES','Tabla capturada FC26','Tabla estimada Atlas','Fecha de actualización no disponible','competición capturada es ambigua','Origen de la tabla no disponible'],
]) {
    test(`UX-02 World metadata preserves zero, unknown progress and calendar days in ${language}`,()=>{
        const {run}=app();run(`state.status={settings:{language:${JSON.stringify(language)}}}`);
        for (const value of [null,undefined,'',false,[],NaN,Infinity,-1,1.1]) {
            assert.equal(run(`worldProgress(${value===undefined?'undefined':typeof value==='number'&&!Number.isFinite(value)?String(value):JSON.stringify(value)})`),'–');
        }
        assert.equal(run('worldProgress(0)'),'0 %');assert.equal(run('worldProgress(1)'),'100 %');
        for (const value of [null,'',false,[],1.5,-1,'Infinity']) assert.equal(run(`worldCount(${JSON.stringify(value)})`),null);
        const view=run(`worldPresentation({tableSource:'fc_aggregate'},{completedRounds:0,totalRounds:38,progress:null,lastUpdateDate:'2026-02-30'})`);
        assert.equal(view.rounds,'0 / 38');assert.equal(view.progress,'–');assert.equal(view.update,noDate);assert.equal(view.source,captured);
        assert.equal(run(`worldDate('2026-02-30')`),'–');assert.notEqual(run(`worldDate('2024-02-29')`),'–');
        assert.equal(run(`worldPresentation({modelId:'internal-v6'}).source`),unknown);
        assert.equal(run(`worldPresentation({tableSource:'atlas_simulation'}).source`),estimated);
        assert.equal(run(`worldAdditionalNotice({tableSource:'fc_aggregate',notice:'<Unknown notice>'})`),'<Unknown notice>');
        const legacy=run(`worldCompetitionCard({leagueEaId:13,leagueName:'<Legacy>',tableSource:'future',tableSourceLabel:'<Original label>'})`);
        assert.match(legacy,/&lt;Original label&gt;/);assert.doesNotMatch(legacy,/<Original label>/);
        assert.ok(run(`worldPresentation({tableSource:'fc_aggregate',items:[{aggregate_only:true}]}).notice`).length>20);

    });
    test(`UX-02 World unavailable player layer does not advertise or render stale leaders in ${language}`,async()=>{
        const {run,page,requests}=app();run(`state.status={settings:{language:${JSON.stringify(language)}}};state.snapshotId=7;state.routeData={id:13}`);
        const pending=run('renderWorldCompetition(()=>true)');
        const stale={player_ea_id:404,display_name:'STALE-LEADER',goals:10,appearances:5};
        requests[0].resolve({snapshotId:7,leagueEaId:13,leagueName:'Controlled',modelId:'internal-v6',tableSource:'fc_aggregate',
            calendar:{},playerStatisticsStatus:'unavailable_competition_ambiguity',items:[{team_ea_id:100,team_name:'Club',matches_played:5}],
            topScorers:[stale],topAssists:[stale],topRatings:[stale],ratingMinimumAppearances:3});await pending;
        assert.equal(requests.length,1);assert.equal(requests[0].path,'/api/snapshots/7/world-leagues/13');
        assert.ok(page.innerHTML.includes(captured));assert.ok(page.innerHTML.includes(noDate));assert.ok(page.innerHTML.includes(ambiguous));
        assert.doesNotMatch(page.innerHTML,/0 %|Season not started|FC26 table \+ Atlas player statistics|internal-v6|STALE-LEADER/);
        assert.equal(run('state.snapshotId'),7);
    });
    test(`UX-02 World list shares origin and unknown-state rules in ${language}`,async()=>{
        const {run,page,requests}=app();page.querySelector=()=>({});
        run(`state.status={settings:{language:${JSON.stringify(language)}}};state.snapshotId=7;state.competitionListTab='atlas'`);
        const pending=run('renderCompetitions(()=>true)');
        requests[0].resolve({competitions:[],worldCompetitions:[
            {leagueEaId:13,leagueName:'Captured',tableSource:'fc_aggregate',tableSourceLabel:'Atlas simulation · FC26-Tabelle',teamCount:2,matchesPlayed:0,completedRounds:0,totalRounds:38,progress:0},
            {leagueEaId:14,leagueName:'Unknown',modelId:'internal-v6',teamCount:2,progress:null,playerStatisticsStatus:'unavailable_competition_ambiguity'},
        ]});await pending;
        assert.equal(requests.length,1);assert.ok(page.innerHTML.includes(captured));assert.ok(page.innerHTML.includes(unknown));assert.ok(page.innerHTML.includes(ambiguous));
        assert.equal((page.innerHTML.match(/0 %/g)||[]).length,1);assert.doesNotMatch(page.innerHTML,/FC26-Tabelle|internal-v6|not started yet/);
        assert.match(page.innerHTML,/data-world-competition="13"/);
    });
}

test("intelligence scopes all seven requests, drops inactive fields and rejects self-comparison", () => {
    const {run} = app();
    for (const agent of ["player", "match", "scout", "squad", "tactical", "director", "commission"]) {
        const expected = {career_id: 1, snapshot_id: 113, agent, model: "local"};
        if (agent === "player" || agent === "scout") Object.assign(expected, {player_id: 20, comparison_id: 21});
        if (agent === "match") expected.fixture_id = 22;
        assert.deepEqual(JSON.parse(run(`JSON.stringify(intelBody(1,113,"${agent}","local","20","21","22"))`)), expected);
        if (agent === "director" || agent === "commission") expected.include_experimental = true;
        assert.deepEqual(JSON.parse(run(`JSON.stringify(intelBody(1,113,"${agent}","local","20","21","22",true))`)), expected);
    }
    assert.throws(() => run('intelBody(1,113,"player","local","20","20","")'), /diferentes/);
    assert.equal(run('intelBody(1,113,"scout","local","20","","").comparison_id'), undefined);
});

test("intelligence keeps product review distinct from execution and escapes model text and evidence", () => {
    const {run} = app();
    run(`const dossier = {id:"abc",agent:"match",model:"<model>",snapshot_id:119,season_index:1,career_id:1,
        status:"completed",qualification:"experimental",created_at:"2026-12-20T14:00:01Z",
        markdown:"# Parecer\\n<img src=x onerror=run()>",evidence:{value:"</pre><script>bad()</script>"}}`);
    const doc = run('intelDocument(dossier,[])');
    assert.match(doc, /outro snapshot #119/);
    assert.match(doc, /data-intel-review/);
    assert.match(doc, /<h3>Parecer<\/h3>/);
    assert.match(doc, /&lt;img/);
    assert.doesNotMatch(doc, /<img|<script|<model/);
    run('dossier.qualification="rejected";dossier.review={decision:"rejected",note:"<img>",reviewer:"<staff>"}');
    const reviewed = run('intelDocument(dossier,[])');
    assert.match(reviewed, /Reprovado/);
    assert.doesNotMatch(reviewed, /data-intel-review|<img|<staff/);
    assert.match(run('intelHistory([dossier],[])'), /data-intel-read/);
    for (const status of ["queued","running","timeout","cancelled","failed"]) {
        const row = run(`intelHistory([{...dossier,status:"${status}",error:"<img>"}],[])`);
        assert.equal(row.includes("data-intel-cancel"), ["queued","running"].includes(status));
        assert.doesNotMatch(row, /data-intel-read|<img/);
    }
});

test("intelligence only opens explicitly rejected failed candidates and never offers approval", () => {
    const {run} = app();
    run(`const refused = {id:"abc",agent:"match",status:"failed",qualification:"rejected",has_candidate:true,
        snapshot_id:113,career_id:1,markdown:"# Texto retido",evidence:{source:"<img>"},error:"<script>"}`);
    assert.match(run("intelHistory([refused],[])"), /Examinar texto recusado/);
    const document = run("intelDocument(refused,[])");
    assert.match(document, /Texto recusado pelo Atlas/);
    assert.match(document, /Texto retido/);
    assert.match(document, /Consultar evidências/);
    assert.match(document, /&lt;script&gt;/);
    assert.doesNotMatch(document, /data-intel-review|Revisão esportiva|<script>|<img>/);
    for (const overrides of [{status:"timeout"}, {status:"cancelled"}, {qualification:"experimental"},
        {qualification:"approved"}, {has_candidate:false}, {has_candidate:"true"}]) {
        const row = run(`intelHistory([{...refused,...${JSON.stringify(overrides)}}],[])`);
        assert.doesNotMatch(row, /data-intel-read/);
    }
});

test("intelligence discards the index if navigation supersedes the requested snapshot", async () => {
    const {run, requests, page} = app();
    const pending = run('renderIntelligence(() => state.snapshotId === 113)');
    assert.equal(requests[0].path, "/api/intelligence?career_id=1&snapshot_id=113");
    run('state.snapshotId = 119');
    page.innerHTML = "new cutoff";
    requests[0].resolve({agents: [], jobs: [], models: [], memory: false});
    await pending;
    assert.equal(page.innerHTML, "new cutoff");
});

test("Commission corrections and retrospectives retain the edition's original cutoff", () => {
    const {run} = app();
    run('const first = {id:"a".repeat(32), snapshot_id:113, turn_kind:"question", status:"completed", qualification:"experimental"}');
    const body = mode => JSON.parse(run(`JSON.stringify(intelTurnBody(1,119,"local"," Priorizar a base. ",${JSON.stringify(mode)},first,119))`));
    assert.deepEqual(body("preference"), {career_id:1, snapshot_id:113, agent:"commission", model:"local",
        question:"Priorizar a base.", turn_kind:"preference", previous_id:"a".repeat(32)});
    assert.equal(body("retrospective").outcome_snapshot_id, 119);
    assert.equal(run('intelCanContinue({...first,qualification:"rejected"})'), false);
    const markup = run('intelDocument({...first, career_id:1, markdown:"# Parecer", created_at:"2026-01-11"},[])');
    assert.match(markup, /data-intel-resume/);
    assert.match(markup, /data-intel-retro/);
    assert.match(markup, /data-intel-decision/);
    assert.match(markup, /data-intel-review/);
});

test("Commission sources open the native month and restore the original selector on back", () => {
    const {run} = app();
    run(`render=async()=>{};
        updateSystemUi=()=>{}; renderBreadcrumbs=()=>{}; setActiveNav=()=>{};
        state.snapshotId=113; state.route="intelligence"; state.routeData={intelligenceEdition:"a".repeat(32)};
        state.history=[{route:state.route,data:state.routeData,careerId:1,snapshotId:113}]; state.historyIndex=0;
        const proof={tool:"get_sporting_report",context:{career_id:1,snapshot_id:119,
                     query_parameters:{month:"2026-03",report:"attributes"}}};
        const target=intelSource(proof);
        navigate(target.route,target.data,true,undefined,proof.context.snapshot_id);`);
    assert.equal(run("state.snapshotId"), 119);
    assert.equal(run("state.seasonReportTab"), "attributes");
    assert.equal(run("attributeReportContext.selection.month"), "2026-03");
    run("goHistory(-1)");
    assert.equal(run("state.snapshotId"), 113);
    assert.equal(run("state.routeData.intelligenceEdition"), "a".repeat(32));
});
