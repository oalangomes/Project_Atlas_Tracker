const maxBody = 1024 * 1024;
const pathPattern = /^\/api\/[a-z0-9-]+(?:\/[a-z0-9-]+)*$/;
const noCache = { "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
    "Cross-Origin-Resource-Policy": "same-origin" };

export function proxyError(status, error) {
    return Response.json({ error }, { status, headers: noCache });
}

export function createProxy(env, { local = false, timeout = 95_000 } = {}) {
    const origin = new URL(env.ATLAS_WEB_UPSTREAM);
    const validLocal = local && origin.protocol === "http:" && origin.hostname === "127.0.0.1";
    const originOnly = origin.pathname === "/" && !origin.search && !origin.hash && !origin.username && !origin.password;
    const quickTunnel = /^[a-z0-9-]+\.trycloudflare\.com$/.test(origin.hostname);
    if ((!validLocal && origin.protocol !== "https:") || !originOnly
            || !/^[A-Za-z0-9_-]{32,256}$/.test(env.ATLAS_WEB_TOKEN ?? "")) {
        throw new Error("Invalid Atlas origin or service credential");
    }
    if (quickTunnel && (local || env.VERCEL_ENV !== "preview"
            || !/^[A-Za-z0-9_-]{32,256}$/.test(env.ATLAS_WEB_PREVIEW_GATEWAY_TOKEN ?? ""))) {
        throw new Error("A temporary tunnel requires an authenticated Preview gateway");
    }
    if (!local && !quickTunnel && (!env.ATLAS_CF_CLIENT_ID || !env.ATLAS_CF_CLIENT_SECRET)) {
        throw new Error("Cloudflare service credentials are required");
    }
    const origins = new Set((env.ATLAS_WEB_ORIGINS ?? "").split(",").map(item => item.trim()).filter(Boolean));
    if (!origins.size) throw new Error("Atlas web origins are required");

    return async function proxy(request) {
        const url = new URL(request.url);
        let path = url.pathname;
        const rewritten = url.searchParams.getAll("__atlas_path");
        if (path === "/api/atlas-proxy") {
            if (rewritten.length !== 1) return proxyError(404, "remote_route_unavailable");
            path = `/api/${rewritten[0]}`;
        } else if (rewritten.length && (rewritten.length !== 1 || `/api/${rewritten[0]}` !== path)) {
            return proxyError(400, "unexpected_proxy_parameter");
        }
        url.searchParams.delete("__atlas_path");
        if (!pathPattern.test(path) || path === "/api/atlas-proxy" || path.length + url.search.length > 8192) {
            return proxyError(404, "remote_route_unavailable");
        }
        if (request.method !== "GET" && request.method !== "POST") return proxyError(405, "method_not_allowed");
        if (quickTunnel && request.method !== "GET") return proxyError(405, "preview_read_only");
        const headers = { Authorization: `Bearer ${env.ATLAS_WEB_TOKEN}`, Accept: "application/json, image/*" };
        if (quickTunnel) {
            headers["X-Atlas-Preview-Gateway"] = env.ATLAS_WEB_PREVIEW_GATEWAY_TOKEN;
        } else if (!local) {
            headers["CF-Access-Client-Id"] = env.ATLAS_CF_CLIENT_ID;
            headers["CF-Access-Client-Secret"] = env.ATLAS_CF_CLIENT_SECRET;
        }
        let body;
        if (request.method === "POST") {
            const browserOrigin = request.headers.get("Origin");
            if (browserOrigin !== url.origin || !origins.has(browserOrigin) || request.headers.get("X-Atlas-Intent") !== "write"
                    || request.headers.get("Content-Type")?.split(";")[0].trim() !== "application/json") {
                return proxyError(403, "write_origin_rejected");
            }
            const key = request.headers.get("Idempotency-Key") ?? "";
            if (!/^[a-f0-9-]{36}$/.test(key)) return proxyError(400, "idempotency_key_required");
            const reader = request.body?.getReader();
            if (!reader) return proxyError(400, "expected_json_object");
            let bytes = 0;
            const chunks = [];
            try {
                for (;;) {
                    const { done, value } = await reader.read();
                    if (done) break;
                    bytes += value.length;
                    if (bytes > maxBody) {
                        void reader.cancel().catch(() => {});
                        return proxyError(413, "request_size");
                    }
                    chunks.push(value);
                }
            } catch {
                return proxyError(400, "invalid_body");
            } finally {
                reader.releaseLock();
            }
            body = Buffer.concat(chunks, bytes);
            Object.assign(headers, { "Content-Type": "application/json", Origin: browserOrigin,
                "X-Atlas-Intent": "write", "Idempotency-Key": key });
        }
        const target = new URL(path + url.search, origin);
        try {
            const signal = AbortSignal.any([request.signal, AbortSignal.timeout(timeout)]);
            const upstream = await fetch(target, { method: request.method, headers, body, signal, redirect: "manual" });
            const type = upstream.headers.get("Content-Type") ?? "";
            if (upstream.headers.get("X-Atlas-Remote") !== "1" || upstream.status === 401
                    || !(type.startsWith("application/json") || type.startsWith("image/"))) {
                if (upstream.body) await upstream.body.cancel();
                return proxyError(503, "atlas_origin_unavailable");
            }
            const responseHeaders = { ...noCache, "Content-Type": type };
            const requestId = upstream.headers.get("X-Request-ID");
            if (requestId) responseHeaders["X-Request-ID"] = requestId;
            return new Response(upstream.body, { status: upstream.status, headers: responseHeaders });
        } catch {
            return proxyError(503, "atlas_origin_unavailable");
        }
    };
}

export default {
    async fetch(request) {
        let proxy;
        try { proxy = createProxy(process.env); }
        catch { return proxyError(503, "atlas_proxy_unconfigured"); }
        return proxy(request);
    },
};
