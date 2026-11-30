// IndexNow (2026-11-30): after a production deploy, tell Bing and the other
// IndexNow engines about sitemap URLs they have not been sent from this machine.
// Google does not take IndexNow; it reads the sitemap. The key is public by
// design - the engines check it at https://rosa.surf/<key>.txt (public/).
// Sent URLs are remembered in ~/.cache/rosa-indexnow-sent.txt, so a deploy that
// adds spots submits only the new pages. A failed submit never fails the deploy.
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, join } from "node:path";

const KEY = "1491830e291c2f9c1bd32763776ae9d0";
const HOST = "rosa.surf";
const CACHE = join(homedir(), ".cache", "rosa-indexnow-sent.txt");
const MAX = 10000; // IndexNow's per-request URL cap

const urls = [...readFileSync("dist/sitemap.xml", "utf8").matchAll(/<loc>([^<]+)<\/loc>/g)].map((m) => m[1]);
const sent = new Set(existsSync(CACHE) ? readFileSync(CACHE, "utf8").split("\n").filter(Boolean) : []);
const fresh = urls.filter((u) => !sent.has(u));
if (!fresh.length) {
  console.log("indexnow: nothing new");
  process.exit(0);
}
for (let i = 0; i < fresh.length; i += MAX) {
  const urlList = fresh.slice(i, i + MAX);
  try {
    const r = await fetch("https://api.indexnow.org/indexnow", {
      method: "POST",
      headers: { "Content-Type": "application/json; charset=utf-8" },
      body: JSON.stringify({ host: HOST, key: KEY, keyLocation: `https://${HOST}/${KEY}.txt`, urlList }),
      signal: AbortSignal.timeout(30000),
    });
    if (r.status !== 200 && r.status !== 202) {
      console.warn(`indexnow: ${r.status} ${(await r.text()).slice(0, 200)}`);
      process.exit(0);
    }
    for (const u of urlList) sent.add(u);
    mkdirSync(dirname(CACHE), { recursive: true });
    writeFileSync(CACHE, [...sent].join("\n") + "\n");
    console.log(`indexnow: ${urlList.length} URLs -> ${r.status}`);
  } catch (e) {
    console.warn(`indexnow: ${e.message}`);
    process.exit(0);
  }
}
