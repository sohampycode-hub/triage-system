import fs from "node:fs";
import path from "node:path";

const appDir = path.resolve(process.cwd(), "app");
const routes = ["page.tsx", "login/page.tsx", "reception/page.tsx", "nurse/page.tsx", "doctor/page.tsx", "admin/page.tsx"];

let failures = 0;

for (const rel of routes) {
  const fullPath = path.join(appDir, rel);
  if (!fs.existsSync(fullPath)) {
    console.error(`MISSING: ${rel}`);
    failures += 1;
    continue;
  }
  const src = fs.readFileSync(fullPath, "utf8");
  const hasMain = src.includes("<main") || src.includes("RoleGuardShell");
  if (!hasMain) {
    console.error(`NO MAIN LANDMARK: ${rel}`);
    failures += 1;
  } else {
    console.log(`OK: ${rel}`);
  }
}

if (failures > 0) {
  process.exit(1);
}