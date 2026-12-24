import assert from "node:assert/strict";
import { createServer } from "node:http";
import { once } from "node:events";
import { randomUUID } from "node:crypto";
import test from "node:test";
import { createProxy } from "./api/atlas-proxy.mjs";

test("private proxy keeps query and scope headers, rejects foreign writes and fails closed", async () => {
    let call;
    const upstream = createServer(async (req, res) => {
        const chunks = [];
        for await (const chunk of req) chunks.push(chunk);
        call = { url: req.url, headers: req.headers, body: Buffer.concat(chunks).toString() };
        res.writeHead(200, { "Content-Type": "application/json", "X-Atlas-Remote": "1", "Cache-Control": "public" });
        res.end('{"ok":true}');
    });
    upstream.listen(0, "127.0.0.1");
    await once(upstream, "listening");
    const base = "http://127.0.0.1:8877";
    const token = "local-test-token-has-more-than-32-characters";
    const env = { ATLAS_WEB_UPSTREAM: `http://127.0.0.1:${upstream.address().port}`, ATLAS_WEB_TOKEN: token, ATLAS_WEB_ORIGINS: base };
    assert.throws(() => createProxy(env));
    const proxy = createProxy(env, { local: true });
    try {
        const request = new Request(base + "/api/atlas-proxy?__atlas_path=careers/1/clock&view=summary", {
            headers: { Authorization: "ignored", Cookie: "ignored=yes", "X-Forwarded-For": "ignored" },
        });
        const read = await proxy(request);
        assert.equal(await read.json().then(value => value.ok), true);
        assert.equal(read.headers.get("Cache-Control"), "private, no-store");
        assert.equal(call.url, "/api/careers/1/clock?view=summary");
        assert.equal(call.headers.authorization, `Bearer ${token}`);
        assert.equal(call.headers.cookie, undefined);
        assert.equal(call.headers["x-forwarded-for"], undefined);
        const originalPath = await proxy(new Request(base + "/api/careers/1/clock?view=summary&__atlas_path=careers/1/clock"));
        assert.equal(originalPath.status, 200);
        await originalPath.body.cancel();
        assert.equal(call.url, "/api/careers/1/clock?view=summary");

        const headers = { "Content-Type": "application/json", "X-Atlas-Intent": "write", "Idempotency-Key": randomUUID() };
        const previous = call;
        const rejected = await proxy(new Request(base + "/api/intelligence", { method: "POST", headers, body: "{}" }));
        assert.equal(rejected.status, 403);
        assert.equal(call, previous);
        const accepted = await proxy(new Request(base + "/api/intelligence", { method: "POST", headers: { ...headers, Origin: base }, body: '{"career_id":1}' }));
        assert.equal(accepted.status, 200);
        assert.equal(call.body, '{"career_id":1}');
        assert.equal(call.headers["idempotency-key"], headers["Idempotency-Key"]);
        assert.equal((await proxy(new Request(base + "/api/media/assets", { method: "DELETE" }))).status, 405);
    } finally {
        upstream.closeAllConnections();
        upstream.close();
        await once(upstream, "close");
    }
    const unavailable = await proxy(new Request(base + "/api/status"));
    assert.equal(unavailable.status, 503);
});

test("temporary tunnel requires a gateway secret and permits only Preview reads", async (t) => {
    const env = {
        ATLAS_WEB_UPSTREAM: "https://fixture-preview.trycloudflare.com",
        ATLAS_WEB_TOKEN: "fixture-origin-token-with-enough-characters",
        ATLAS_WEB_PREVIEW_GATEWAY_TOKEN: "fixture-gateway-token-with-enough-characters",
        ATLAS_WEB_ORIGINS: "https://fixture-preview.vercel.app",
        VERCEL_ENV: "preview",
    };
    assert.throws(() => createProxy({ ...env, VERCEL_ENV: "production" }));
    assert.throws(() => createProxy({ ...env, ATLAS_WEB_PREVIEW_GATEWAY_TOKEN: "" }));
    const stub = t.mock.method(globalThis, "fetch", async (target, options) => {
        assert.equal(target.href, env.ATLAS_WEB_UPSTREAM + "/api/status");
        assert.equal(options.headers.Authorization, `Bearer ${env.ATLAS_WEB_TOKEN}`);
        assert.equal(options.headers["X-Atlas-Preview-Gateway"], env.ATLAS_WEB_PREVIEW_GATEWAY_TOKEN);
        return Response.json({ remote: true }, { headers: { "X-Atlas-Remote": "1" } });
    });
    const proxy = createProxy(env);
    const requestUrl = env.ATLAS_WEB_ORIGINS + "/api/status";
    assert.equal((await proxy(new Request(requestUrl, { method: "POST", body: "{}" }))).status, 405);
    assert.equal(await (await proxy(new Request(requestUrl))).json().then(value => value.remote), true);
    assert.equal(stub.mock.callCount(), 1);
});
