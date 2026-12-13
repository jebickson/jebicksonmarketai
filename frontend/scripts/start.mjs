import { cpSync, existsSync } from "node:fs";
import { fileURLToPath } from "node:url";

const from = fileURLToPath(new URL("../.next/static", import.meta.url));
const to = fileURLToPath(new URL("../.next/standalone/.next/static", import.meta.url));
if (!existsSync(from)) throw new Error("Run npm run build before starting the production server.");
cpSync(from, to, { recursive: true });
process.env.HOSTNAME = process.env.JEBITRADE_HOST || "127.0.0.1";
await import("../.next/standalone/server.js");
