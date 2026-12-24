import { createServer } from "node:http";
import { Readable } from "node:stream";
import { pipeline } from "node:stream/promises";
import { readFile } from "node:fs/promises";
import { timingSafeEqual } from "node:crypto";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { createProxy, proxyError } from "../web/private/api/atlas-proxy.mjs";

const port = Number(process.env.ATLAS_WEB_PREVIEW_PORT || 8877);
const password = process.env.ATLAS_WEB_PREVIEW_PASSWORD ?? "";
if (!Number.isInteger(port) || port < 1 || port > 65535 || password.length < 16) {
    throw new Error("Set a local preview port and ATLAS_WEB_PREVIEW_PASSWORD of at least 16 characters.");
}
const base = `http://127.0.0.1:${port}`;
const expected = Buffer.from(`Basic ${Buffer.from(`atlas:${password}`).toString("base64")}`);
const proxy = createProxy({ ...process.env, ATLAS_WEB_ORIGINS: base }, { local: true });
const root = fileURLToPath(new URL("../frontend/.build/private-web/public/", import.meta.url));
const mime = { html: "text/html", css: "text/css", js: "application/javascript", svg: "image/svg+xml", png: "image/png", webp: "image/webp" };

const server = createServer(async (incoming, outgoing) => {
    try {
        const supplied = Buffer.from(incoming.headers.authorization ?? "");
        if (supplied.length !== expected.length || !timingSafeEqual(supplied, expected)) {
            outgoing.writeHead(401, { "WWW-Authenticate": 'Basic realm="Atlas local"', "Cache-Control": "private, no-store" }).end();
            return;
        }
        const url = new URL(base + incoming.url);
        let response;
        if (url.pathname.startsWith("/api/")) {
            const method = incoming.method;
            const body = method === "POST" ? Readable.toWeb(incoming) : undefined;
            const abort = new AbortController();
            outgoing.on("close", () => { if (!outgoing.writableEnded) abort.abort(); });
            response = await proxy(new Request(url, { method, body, duplex: "half", headers: incoming.headers, signal: abort.signal }));
        } else {
            const filename = url.pathname === "/" ? "index.html" : url.pathname.slice(1);
            if (!/^(?:index\.html|app\.js|styles\.css|flags\/[a-zA-Z0-9-]+\.(?:svg|png|webp))$/.test(filename)) {
                response = proxyError(404, "not_found");
            } else {
                const data = await readFile(join(root, filename));
                response = new Response(data, { headers: { "Content-Type": mime[filename.split(".").at(-1)],
                    "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff" } });
            }
        }
        outgoing.writeHead(response.status, Object.fromEntries(response.headers));
        if (incoming.method === "HEAD" || !response.body) outgoing.end();
        else await pipeline(Readable.fromWeb(response.body), outgoing);
    } catch {
        if (!outgoing.headersSent) outgoing.writeHead(500, { "Cache-Control": "private, no-store" }).end();
        else outgoing.destroy();
    }
});
server.listen(port, "127.0.0.1", () => console.log(`Atlas private web preview at ${base}`));
