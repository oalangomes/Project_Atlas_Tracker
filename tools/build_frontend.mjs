import { execFileSync } from "node:child_process";
import { mkdtemp, readFile, rm, rmdir } from "node:fs/promises";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const require = createRequire(new URL("../frontend/package.json", import.meta.url));
const tsc = require.resolve("typescript/lib/tsc.js");
const args = process.argv.slice(2);
if (args.length > 1 || (args.length === 1 && args[0] !== "--check")) {
  throw new Error("Usage: node tools/build_frontend.mjs [--check]");
}
const check = args[0] === "--check";
const temporary = check ? await mkdtemp(join(tmpdir(), "atlas-frontend-")) : null;
try {
  const compilerArgs = [tsc, "--project", join(root, "frontend", "tsconfig.json")];
  if (check) compilerArgs.push("--outFile", join(temporary, "app.js"));
  // tsconfig owns the source list and strict settings for both builds and CI.
  execFileSync(process.execPath, compilerArgs, { cwd: root, stdio: "inherit" });
  if (check) {
    const normalize = text => text.replace(/\r\n/g, "\n");
    const generated = await readFile(join(temporary, "app.js"), "utf8");
    const deployed = await readFile(join(root, "atlas", "static", "app.js"), "utf8");
    if (normalize(generated) !== normalize(deployed)) {
      throw new Error("atlas/static/app.js differs from the source. Build frontend/.build/app.js and use the documented publication procedure.");
    }
    console.log("Strict TypeScript build matches atlas/static/app.js.");
  } else {
    console.log("Candidate bundle built at frontend/.build/app.js.");
  }
} finally {
  if (temporary) {
    await rm(join(temporary, "app.js"), { force: true });
    await rmdir(temporary);
  }
}
