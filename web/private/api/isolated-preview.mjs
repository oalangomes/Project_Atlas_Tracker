import { timingSafeEqual } from "node:crypto";
import { readFile } from "node:fs/promises";
import { extname, join } from "node:path";
import { createProxy, proxyError } from "../server/atlas-upstream.mjs";

const headers = {
    "Cache-Control": "private, no-store",
    "X-Content-Type-Options": "nosniff",
    "X-Robots-Tag": "noindex, nofollow",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Content-Security-Policy": "frame-ancestors 'none'; form-action 'self'; object-src 'none'; base-uri 'self'",
};
const staticPath = /^(?:\/index\.html|\/app\.js|\/styles\.css|\/flags\/[a-zA-Z0-9-]+\.(?:svg|png|webp))$/;
const mime = { ".html": "text/html; charset=utf-8", ".js": "application/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml", ".png": "image/png", ".webp": "image/webp" };

export function createIsolatedPreview(env, { assetRoot = join(process.cwd(), "preview-assets"), proxy } = {}) {
    const password = env.ATLAS_WEB_PREVIEW_PASSWORD ?? "";
    if (env.VERCEL_ENV !== "preview" || !/^[A-Za-z0-9_-]{32,256}$/.test(password)) {
        throw new Error("Isolated Preview requires a strong credential and the Preview environment");
    }
    const upstream = proxy ?? createProxy(env);
    const expected = Buffer.from(`Basic ${Buffer.from(`atlas:${password}`).toString("base64")}`);
    return async function serve(request) {
        const auth = Buffer.from(request.headers.get("Authorization") ?? "", "utf8");
        if (auth.length !== expected.length || !timingSafeEqual(auth, expected)) {
            return new Response("Atlas private preview\n", { status: 401, headers: { ...headers,
                "Content-Type": "text/plain; charset=utf-8", "WWW-Authenticate": 'Basic realm="Atlas Preview", charset="UTF-8"' } });
        }
        if (request.method !== "GET" && request.method !== "HEAD") return proxyError(405, "preview_read_only");
        const url = new URL(request.url);
        const rewritten = url.searchParams.getAll("__atlas_route");
        let path = url.pathname;
        if (path === "/api/isolated-preview") {
            if (rewritten.length !== 1) return proxyError(404, "not_found");
            path = "/" + rewritten[0];
        } else if (rewritten.length && (rewritten.length !== 1 || (path !== "/" + rewritten[0]
                && !(path === "/" && rewritten[0] === "index.html")))) {
            return proxyError(400, "unexpected_proxy_parameter");
        }
        url.searchParams.delete("__atlas_route");
        if (path.startsWith("/api/") && path !== "/api/isolated-preview") {
            if (request.method !== "GET") return proxyError(405, "method_not_allowed");
            url.pathname = path;
            return upstream(new Request(url, { signal: request.signal }));
        }
        if (path === "/") path = "/index.html";
        if (!staticPath.test(path)) return proxyError(404, "not_found");
        try {
            const data = await readFile(join(assetRoot, path.slice(1)));
            return new Response(request.method === "HEAD" ? null : data,
                { headers: { ...headers, "Content-Type": mime[extname(path)] } });
        } catch (error) {
            if (error.code === "ENOENT") return proxyError(404, "not_found");
            return proxyError(500, "asset_unavailable");
        }
    };
}

export default {
    async fetch(request) {
        let serve;
        try { serve = createIsolatedPreview(process.env); }
        catch { return proxyError(503, "atlas_preview_unconfigured"); }
        return serve(request);
    },
};
