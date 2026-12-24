import { createHash } from "node:crypto";
import { copyFile, mkdir, readFile, readdir, writeFile } from "node:fs/promises";
import { spawnSync } from "node:child_process";
import { dirname, join, relative } from "node:path";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../", import.meta.url));
const output = join(root, "frontend/.build/atlas-isolated-preview");
const normalPackage = join(root, "frontend/.build/private-web");
const compiled = spawnSync(process.execPath, [join(root, "tools/build_private_web.mjs")], { cwd: root, stdio: "inherit" });
if (compiled.status !== 0) process.exit(compiled.status || 1);

const manifest = JSON.parse(await readFile(join(normalPackage, "manifest.json"), "utf8"));
const assets = Object.keys(manifest.files).filter(name => name.startsWith("public/"));
const sources = new Map(assets.map(name => [`preview-assets/${name.slice(7)}`, join(normalPackage, name)]));
sources.set("api/isolated-preview.mjs", join(root, "web/private/api/isolated-preview.mjs"));
sources.set("server/atlas-upstream.mjs", join(normalPackage, "api/atlas-proxy.mjs"));
const generated = new Map([
    ["public/robots.txt", "User-agent: *\nDisallow: /\n"],
    ["vercel.json", JSON.stringify({
        $schema: "https://openapi.vercel.sh/vercel.json", framework: null, buildCommand: "", installCommand: "",
        outputDirectory: "public", git: { deploymentEnabled: false },
        functions: { "api/isolated-preview.mjs": { includeFiles: "preview-assets/**", maxDuration: 120 } },
        rewrites: [
            { source: "/", destination: "/api/isolated-preview?__atlas_route=index.html" },
            { source: "/:resource*", destination: "/api/isolated-preview?__atlas_route=:resource*" },
        ],
    }, null, 2) + "\n"],
]);
const expected = new Set([...sources.keys(), ...generated.keys(), "manifest.json"]);
await mkdir(output, { recursive: true });
for (const entry of await readdir(output, { recursive: true, withFileTypes: true })) {
    const name = relative(output, join(entry.parentPath, entry.name)).replaceAll("\\", "/");
    if (entry.isSymbolicLink() || (!entry.isDirectory() && !expected.has(name))) throw new Error(`Unexpected file: ${name}`);
}
const files = {};
for (const name of [...sources.keys(), ...generated.keys()]) {
    const path = join(output, name);
    await mkdir(dirname(path), { recursive: true });
    if (sources.has(name)) await copyFile(sources.get(name), path);
    else await writeFile(path, generated.get(name));
    const data = await readFile(path);
    files[name] = { bytes: data.length, sha256: createHash("sha256").update(data).digest("hex") };
}
await writeFile(join(output, "manifest.json"), JSON.stringify({ commit: manifest.commit, files }, null, 2) + "\n");
console.log(`Isolated Preview package at ${output} (${Object.keys(files).length} files plus manifest).`);
