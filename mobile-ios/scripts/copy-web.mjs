// Copies the shared app (../web) into www/ and writes www/js/config.js for this platform.
// Server URL: set AMI_SERVER_URL, or put SERVER_URL=https://... in a .env file next to package.json.
// Leave it empty and the app runs in "device mode" with built-in sample events (works offline).
import { cpSync, rmSync, writeFileSync, readFileSync, existsSync } from "node:fs";
import { fileURLToPath } from "node:url";
import path from "node:path";

const platform = process.argv[2] || "ios";
const here = path.dirname(fileURLToPath(import.meta.url));
const proj = path.resolve(here, "..");
const web = path.resolve(proj, "..", "web");
const www = path.join(proj, "www");

let server = process.env.AMI_SERVER_URL || "";
const envFile = path.join(proj, ".env");
if (!server && existsSync(envFile)) {
  const m = readFileSync(envFile, "utf8").match(/^SERVER_URL=(.*)$/m);
  if (m) server = m[1].trim();
}
if (server && !/^https:\/\//.test(server)) {
  console.warn("Warning: SERVER_URL should start with https:// (" + (platform === "ios" ? "iOS blocks plain http" : "Android blocks plain http") + ").");
}
rmSync(www, { recursive: true, force: true });
cpSync(web, www, { recursive: true });
writeFileSync(path.join(www, "js", "config.js"),
  `window.AMI_CONFIG = { platform: ${JSON.stringify(platform)}, serverUrl: ${JSON.stringify(server)} };\n`);
console.log(`Copied web app to www/ for ${platform}. Server: ${server || "(none: device mode with sample events)"}`);
