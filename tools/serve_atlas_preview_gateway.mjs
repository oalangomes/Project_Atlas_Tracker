import { createServer, request } from "node:http";
import { timingSafeEqual } from "node:crypto";
import { pipeline } from "node:stream";

const listenPort = Number(process.env.ATLAS_WEB_GATEWAY_PORT || 8879);
const atlasPort = Number(process.env.ATLAS_WEB_ORIGIN_PORT || 8878);
const secret = process.env.ATLAS_WEB_PREVIEW_GATEWAY_TOKEN ?? "";
if (![listenPort, atlasPort].every(port => Number.isInteger(port) && port > 0 && port < 65536)
        || listenPort === atlasPort || !/^[A-Za-z0-9_-]{32,256}$/.test(secret)) {
    throw new Error("A preview gateway requires distinct ports and a strong gateway token");
}
const expected = Buffer.from(secret, "utf8");
const privateHeaders = { "Cache-Control": "private, no-store", "Content-Type": "application/json" };
const server = createServer((incoming, outgoing) => {
    const reject = (status, error) => outgoing.writeHead(status, privateHeaders).end(JSON.stringify({ error }));
    const header = incoming.headers["x-atlas-preview-gateway"];
    const supplied = Buffer.from(typeof header === "string" ? header : "", "utf8");
    if (supplied.length !== expected.length || !timingSafeEqual(supplied, expected)) {
        return reject(401, "gateway_authentication_required");
    }
    if (incoming.method !== "GET") return reject(405, "preview_read_only");
    const path = incoming.url ?? "";
    if (path.length > 8192 || !/^\/api\/[a-z0-9-]+(?:\/[a-z0-9-]+)*(?:\?[^#]*)?$/.test(path)) {
        return reject(404, "remote_route_unavailable");
    }
    const origin = request({ host: "127.0.0.1", port: atlasPort, path, method: "GET",
        headers: { Authorization: incoming.headers.authorization ?? "" } }, response => {
        const headers = { ...privateHeaders, "Content-Type": response.headers["content-type"] ?? "application/json",
            "X-Content-Type-Options": "nosniff" };
        for (const name of ["x-atlas-remote", "x-request-id", "content-length"]) {
            if (response.headers[name]) headers[name] = response.headers[name];
        }
        outgoing.writeHead(response.statusCode, headers);
        pipeline(response, outgoing, () => {});
    });
    origin.setTimeout(92_000, () => origin.destroy());
    origin.on("error", () => {
        if (!outgoing.headersSent) reject(503, "atlas_origin_unavailable");
        else outgoing.destroy();
    });
    outgoing.on("close", () => { if (!outgoing.writableEnded) origin.destroy(); });
    origin.end();
});
server.listen(listenPort, "127.0.0.1", () => console.log(`Atlas Preview gateway at 127.0.0.1:${listenPort}`));
