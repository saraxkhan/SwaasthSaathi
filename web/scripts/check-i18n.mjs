import fs from "node:fs";
import path from "node:path";

const en = JSON.parse(fs.readFileSync(path.resolve("src/i18n/en.json"), "utf8"));
const hi = JSON.parse(fs.readFileSync(path.resolve("src/i18n/hi.json"), "utf8"));

function flattenKeys(obj, prefix = "") {
  const keys = [];
  for (const [k, v] of Object.entries(obj)) {
    const p = prefix ? `${prefix}.${k}` : k;
    if (v && typeof v === "object" && !Array.isArray(v)) {
      keys.push(...flattenKeys(v, p));
    } else {
      keys.push(p);
    }
  }
  return keys.sort();
}

const enKeys = flattenKeys(en);
const hiKeys = flattenKeys(hi);
const missingInHi = enKeys.filter((k) => !hiKeys.includes(k));
const missingInEn = hiKeys.filter((k) => !enKeys.includes(k));

if (missingInHi.length || missingInEn.length) {
  console.error("i18n parity check FAILED:");
  if (missingInHi.length) console.error("Missing in hi.json:", missingInHi);
  if (missingInEn.length) console.error("Missing in en.json:", missingInEn);
  process.exit(1);
}
console.log(`i18n parity check PASSED: ${enKeys.length} keys match 100% between en.json and hi.json`);
