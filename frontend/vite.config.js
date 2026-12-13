import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { createHash } from "node:crypto";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

// Keep each Windows user's Vite cache separate, including sandboxed sessions.
const cacheId = createHash("sha256")
  .update(`${process.env.USERDOMAIN || ""}:${process.env.USERNAME || process.env.USER || "unknown"}:${fileURLToPath(new URL(".", import.meta.url))}`)
  .digest("hex").slice(0, 16);

export default defineConfig({
  plugins: [react()],
  cacheDir: join(tmpdir(), `neko-vite-${cacheId}`),
  server: { port: 5173 },
});
