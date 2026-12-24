import assert from "node:assert/strict";
import { fileURLToPath } from "node:url";
import test from "node:test";
import { createIsolatedPreview } from "../../frontend/.build/atlas-isolated-preview/api/isolated-preview.mjs";

test("the isolated deployment authenticates the shell, direct assets and every API route", async () => {
    const password = "isolated-preview-test-password-only";
    const env = { VERCEL_ENV: "preview", ATLAS_WEB_PREVIEW_PASSWORD: password };
    const calls = [];
    const options = {
        assetRoot: fileURLToPath(new URL("../../frontend/.build/atlas-isolated-preview/preview-assets/", import.meta.url)),
        proxy(request) {
            calls.push(request);
            return Response.json({ snapshotCount: 1 });
        },
    };
    assert.throws(() => createIsolatedPreview({ ...env, VERCEL_ENV: "production" }, options));
    const preview = createIsolatedPreview(env, options);
    const site = "https://atlas-test-preview.vercel.app";
    for (const path of ["/", "/app.js", "/styles.css", "/api/status", "/api/isolated-preview?__atlas_route=api/status"]) {
        const denied = await preview(new Request(site + path));
        assert.equal(denied.status, 401, path);
        assert.match(denied.headers.get("WWW-Authenticate"), /^Basic/);
        assert.equal(denied.headers.get("Cache-Control"), "private, no-store");
    }
    assert.equal(calls.length, 0);
    const headers = { Authorization: `Basic ${Buffer.from(`atlas:${password}`).toString("base64")}` };
    const shell = await preview(new Request(site + "/api/isolated-preview?__atlas_route=index.html", { headers }));
    assert.equal(shell.status, 200);
    assert.match(await shell.text(), /atlas-mode/);
    assert.equal((await preview(new Request(site + "/api/isolated-preview?__atlas_route=app.js", { headers }))).status, 200);
    const data = await preview(new Request(site + "/api/isolated-preview?__atlas_route=api/status", { headers }));
    assert.deepEqual(await data.json(), { snapshotCount: 1 });
    assert.equal(new URL(calls[0].url).pathname, "/api/status");
    assert.equal(calls[0].headers.get("Authorization"), null);
    assert.equal((await preview(new Request(site + "/api/status", { method: "POST", headers }))).status, 405);
    assert.equal((await preview(new Request(site + "/server/atlas-upstream.mjs", { headers }))).status, 404);
});
