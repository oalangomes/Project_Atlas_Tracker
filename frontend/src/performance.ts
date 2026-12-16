// Local, opt-in measurement. No response bodies, credentials or persistent storage.
type PerfContext = {route: string; careerId: number | null; snapshotId: number | null;
    workspaceId?: string; subview?: string; entityId?: number};
type PerfRequest = {path: string; source: "network" | "memory" | "inflight";
    startedMs: number; elapsedMs?: number; status?: number; bytes?: number; failed?: boolean};
type PerfRun = PerfContext & {id: number; startedAt: string; outcome: string;
    startedFromNavigationMs: number;
    firstDataDomMs: number | null; firstDataFrameMs: number | null;
    completeDomMs: number | null; completeFrameMs: number | null;
    hidden: boolean; requests: PerfRequest[]};

class AtlasPerformanceCollector {
    readonly runs: PerfRun[] = [];
    private starts = new Map<number, number>();
    private deferred = new Set<number>();
    private nextId = 0;
    constructor(private clock: () => number, private frame: (callback: () => void) => void,
                private hidden: () => boolean = () => false) {}

    begin(context: PerfContext): number {
        const previous = this.current();
        if (previous) previous.outcome = "superseded";
        const id = ++this.nextId;
        const start = this.clock();
        this.starts.set(id, start);
        this.runs.push({...context, id, startedAt: new Date().toISOString(), outcome: "running",
            startedFromNavigationMs: start,
            firstDataDomMs: null, firstDataFrameMs: null, completeDomMs: null,
            completeFrameMs: null, hidden: this.hidden(), requests: []});
        if (this.runs.length > 50) {
            const old = this.runs.shift()!;
            this.starts.delete(old.id);
            this.deferred.delete(old.id);
        }
        return id;
    }
    current(): PerfRun | undefined {
        const run = this.runs[this.runs.length - 1];
        return run?.outcome === "running" ? run : undefined;
    }
    private find(id: number): PerfRun | undefined { return this.runs.find(run => run.id === id); }
    private elapsed(id: number): number { return this.clock() - this.starts.get(id)!; }
    defer(id: number | undefined): void { if (id !== undefined) this.deferred.add(id); }
    first(id: number | undefined): void {
        const run = id === undefined ? undefined : this.find(id);
        if (!run || run.outcome !== "running" || run.firstDataDomMs !== null) return;
        run.firstDataDomMs = this.elapsed(run.id);
        run.hidden ||= this.hidden();
        this.frame(() => {
            if (this.runs[this.runs.length - 1]?.id !== run.id || !this.starts.has(run.id)) return;
            run.hidden ||= this.hidden();
            if (!run.hidden) run.firstDataFrameMs = this.elapsed(run.id);
        });
    }
    finish(id: number | undefined, outcome = "ready", force = false): void {
        const run = id === undefined ? undefined : this.find(id);
        if (!run || run.outcome !== "running" || (!force && this.deferred.has(run.id))) return;
        this.deferred.delete(run.id);
        run.outcome = outcome;
        run.completeDomMs = this.elapsed(run.id);
        run.hidden ||= this.hidden();
        this.frame(() => {
            if (this.runs[this.runs.length - 1]?.id !== run.id || !this.starts.has(run.id)) return;
            run.hidden ||= this.hidden();
            if (!run.hidden) run.completeFrameMs = this.elapsed(run.id);
        });
    }
    request(path: string, source: PerfRequest["source"]): ((status?: number, bytes?: number, failed?: boolean) => void) | undefined {
        const run = this.current();
        // Keep only football/read paths; never capture config, auth, payloads or search text.
        if (!run || !/^\/api\/(snapshots\/\d+\/|careers\/\d+\/(analysis|sporting-reports|coverage-audit))/.test(path)
            || run.requests.length >= 200) return;
        const [pathname, query] = path.split("?");
        const safe = new URLSearchParams();
        const allowed = new Set(["view", "first", "second", "snapshot_id", "season_index", "month",
            "start_month", "end_month", "position", "competition", "utilization", "opponentDivision"]);
        new URLSearchParams(query).forEach((value, key) => { if (allowed.has(key)) safe.set(key, value); });
        const item: PerfRequest = {path: pathname + (safe.size ? `?${safe}` : ""), source,
            startedMs: this.elapsed(run.id)};
        run.requests.push(item);
        const start = this.clock();
        return (status, bytes, failed = false) => {
            item.elapsedMs = this.clock() - start;
            if (status !== undefined) item.status = status;
            if (bytes !== undefined && Number.isFinite(bytes) && bytes >= 0) item.bytes = bytes;
            item.failed = failed;
        };
    }
    export(): string {
        return JSON.stringify({version: "atlas-browser-performance-v1", exportedAt: new Date().toISOString(),
            frameMethod: "two requestAnimationFrame callbacks; frame opportunity, not physical paint or image completion",
            limits: "Process, OS cache, competing work and derived-state generation must be documented by the operator",
            runs: this.runs}, null, 2);
    }
}

let atlasPerf: AtlasPerformanceCollector | undefined;
function performanceCollector(): AtlasPerformanceCollector | undefined {
    if (typeof window === "undefined" || new URLSearchParams(window.location?.search).get("atlas_perf") !== "1") return;
    if (!atlasPerf) {
        atlasPerf = new AtlasPerformanceCollector(() => performance.now(),
            callback => requestAnimationFrame(() => requestAnimationFrame(callback)),
            () => document.visibilityState !== "visible");
        const button = document.createElement("button");
        button.className = "button";
        button.textContent = "PERF-01 · Exportar medição JSON";
        button.style.cssText = "position:fixed;right:16px;bottom:16px;z-index:10000";
        button.onclick = () => downloadText("atlas-browser-performance.json", atlasPerf!.export(), "application/json");
        document.body.append(button);
    }
    return atlasPerf;
}
function beginPerformanceRun(subview?: string): number | undefined {
    return performanceCollector()?.begin({route: state.route, careerId: state.careerId,
        snapshotId: state.snapshotId, workspaceId: state.status?.workspace?.id,
        subview: subview || (state.route === "analysis" ? state.analysisTab : state.route === "season-report" ? state.seasonReportTab : undefined),
        entityId: Number(state.routeData.id) || undefined});
}
function currentPerformanceRun(): number | undefined { return performanceCollector()?.current()?.id; }
function firstPerformanceData(id: number | undefined): void { performanceCollector()?.first(id); }
function finishPerformanceRun(id: number | undefined, outcome = "ready", force = false): void {
    performanceCollector()?.finish(id, outcome, force);
}
