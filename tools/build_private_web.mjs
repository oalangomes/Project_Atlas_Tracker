import { createHash } from "node:crypto";
import { copyFile, mkdir, readFile, readdir, writeFile } from "node:fs/promises";
import { spawnSync } from "node:child_process";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../", import.meta.url));
const build = spawnSync(process.execPath, [join(root, "tools/build_frontend.mjs")], { cwd: root, stdio: "inherit" });
if (build.status !== 0) process.exit(build.status || 1);

const output = join(root, "frontend/.build/private-web");
const gitRoot = resolve(root).replaceAll("\\", "/");
const revision = spawnSync("git", ["-c", `safe.directory=${gitRoot}`, "rev-parse", "HEAD"], { cwd: root, encoding: "utf-8" });
const manifest = { commit: revision.status === 0 ? revision.stdout.trim() : null, files: {} };
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const expected = new Set(["public/index.html", "public/app.js", "public/styles.css", "api/atlas-proxy.mjs", "vercel.json"]);
const flags = await readdir(join(root, "atlas/static/flags"), { withFileTypes: true });
for (const flag of flags) {
    if (flag.isFile() && /^[a-z0-9-]+\.(svg|png|webp)$/i.test(flag.name)) expected.add(`public/flags/${flag.name}`);
}
await mkdir(output, { recursive: true });
for (const name of await readdir(output, { recursive: true, withFileTypes: true })) {
    const relativeParent = name.parentPath.slice(output.length).replaceAll("\\", "/").replace(/^\//, "");
    const path = [relativeParent, name.name].filter(Boolean).join("/");
    if (name.isSymbolicLink() || (!name.isDirectory() && path !== "manifest.json" && !expected.has(path))) {
        throw new Error(`Unexpected path in publication directory: ${path}. Use an empty publication directory.`);
    }
}
const js = await readFile(join(root, "frontend/.build/app.js"));
const css = await readFile(join(root, "atlas/static/styles.css"));
const html = (await readFile(join(root, "atlas/static/index.html"), "utf8"))
    .replace(/href="\/styles\.css(?:\?[^"\s]+)?"/, `href="/styles.css?v=${sha(css).slice(0, 16)}"`)
    .replace(/src="\/app\.js(?:\?[^"\s]+)?"/, `src="/app.js?v=${sha(js).slice(0, 16)}"`)
    .replace("</head>", '  <meta name="atlas-mode" content="private-web">\n</head>');
for (const path of expected) {
    const dest = join(output, path);
    await mkdir(dirname(dest), { recursive: true });
    if (path === "public/index.html") await writeFile(dest, html);
    else if (path === "public/app.js") await writeFile(dest, js);
    else if (path === "public/styles.css") await writeFile(dest, css);
    else await copyFile(join(root, path.startsWith("public/") ? `atlas/static/${path.slice(7)}` : `web/private/${path}`), dest);
    const bytes = await readFile(dest);
    manifest.files[path] = { bytes: bytes.length, sha256: sha(bytes) };
}
await writeFile(join(output, "manifest.json"), JSON.stringify(manifest, null, 2) + "\n");
console.log(`Private web package at ${output} (${expected.size} files plus manifest).`);
