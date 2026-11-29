// Per-spot share cards (OPEN-ITEMS 35c, 2026-10-09): one 1200x630 JPEG per spot at
// dist/og/spot/{id}.jpg, the og:image / twitter:image of that spot's prerendered shell.
// The overlay (mark, name, "town, region") is src/ogCard.ts's SVG, rasterised by resvg
// with the committed Inter TTFs (scripts/og-fonts, OFL - resvg cannot read woff2), then
// composited over the spot's own satellite frame (2026-11-29: Esri World Imagery, the
// imagery of the app's map cards, one `export` request a spot) and JPEG-encoded by sharp.
// Static on purpose: crawlers cache an og:image for days, so a rating baked in would be
// stale and wrong.
//
// Cards are cached outside the repo (~/.cache/rosa-og-cards, shared by every worktree on
// the machine - a cold fleet is one Esri request a spot, ~20 min) keyed by the template
// version, the text they carry and the spot's coordinates, so a rebuild - the VM redeploys
// on every spot-list change (deploy/oracle/publish.sh 3b) - fetches and renders only new,
// renamed or moved spots. A spot whose imagery cannot be fetched gets the old card (the
// darkened og.jpg photo) for this build and is not cached, so the next build tries again.
//
// Must run after `vite build` (and after the SSR bundle exists): dist is wiped by a
// fresh build, and these files must never enter the service worker's precache.
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readFileSync, renameSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { Resvg } from "@resvg/resvg-js";
import sharp from "sharp";

const HERE = dirname(fileURLToPath(import.meta.url));
const WEB = join(HERE, "..");
const FONTS = [join(HERE, "og-fonts/Inter-Bold.ttf"), join(HERE, "og-fonts/Inter-Regular.ttf")];
const CACHE = join(homedir(), ".cache/rosa-og-cards");
const QUALITY = 50;
const PARALLEL = 16;
const IMAGERY = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/export";

const { OG_CARD_VERSION, OG_H, OG_W, cardWhere, ogCardSvg, satBbox } = await import(join(WEB, "dist-ssr/prerender-entry.js"));

const fav = readFileSync(join(WEB, "public/favicon.svg"), "utf8");
const mark = { d: fav.match(/<path[^>]*\sd="([^"]+)"/)[1], viewBox: fav.match(/viewBox="([^"]+)"/)[1] };

/** og.jpg dimmed and softened once - the background of a card whose imagery failed. */
const base = await sharp(join(WEB, "public/og.jpg"))
  .resize(OG_W, OG_H)
  .blur(2.5)
  .modulate({ brightness: 0.62 })
  .raw()
  .toBuffer({ resolveWithObject: true });

const key = (sp) =>
  createHash("sha1")
    .update(JSON.stringify([OG_CARD_VERSION, QUALITY, sp.name, cardWhere(sp), sp.lat, sp.lon]))
    .digest("hex")
    .slice(0, 16);

/** The spot's satellite frame as a JPEG, or null when Esri does not return one. A frame
    that fails is tried once more a quarter tighter: `export` answers 500 for any frame
    touching a broken source cell (plages-des-galets, 2026-11-29), and the tighter frame
    cleared it. */
async function satellite(sp) {
  for (const scale of [1, 0.75]) {
    try {
      const r = await fetch(
        `${IMAGERY}?bbox=${satBbox(sp.lat, sp.lon, scale).join(",")}&bboxSR=3857&imageSR=3857&size=${OG_W},${OG_H}&format=jpg&f=image`,
        { signal: AbortSignal.timeout(30000) },
      );
      // ArcGIS reports an error as JSON under a 200
      if (r.ok && r.headers.get("content-type")?.startsWith("image/")) return Buffer.from(await r.arrayBuffer());
    } catch {
      // next frame, then the photo
    }
  }
  return null;
}

async function render(sp, sat) {
  const svg = ogCardSvg(sp, mark, sat ? "Imagery © Esri" : "");
  const png = new Resvg(svg, {
    fitTo: { mode: "width", value: OG_W },
    font: { fontFiles: FONTS, loadSystemFonts: false, defaultFontFamily: "Inter" },
  })
    .render()
    .asPng();
  return (sat ? sharp(sat).resize(OG_W, OG_H, { fit: "fill" }) : sharp(base.data, { raw: base.info }))
    .composite([{ input: png }])
    .jpeg({ quality: QUALITY, mozjpeg: true })
    .toBuffer();
}

/** Write a card for every [id, spot] into dist/og/spot; returns counts and timing.
    `plain` counts the cards that fell back to the photo. */
export async function writeCards(entries, dist) {
  mkdirSync(CACHE, { recursive: true });
  const out = join(dist, "og/spot");
  mkdirSync(out, { recursive: true });
  let rendered = 0;
  let plain = 0;
  let bytes = 0;
  const t0 = Date.now();
  let next = 0;
  const worker = async () => {
    while (next < entries.length) {
      const [id, sp] = entries[next++];
      const cached = join(CACHE, `${key(sp)}.jpg`);
      let jpg;
      if (existsSync(cached)) jpg = readFileSync(cached);
      else {
        const sat = await satellite(sp);
        jpg = await render(sp, sat);
        rendered += 1;
        if (sat) {
          // rename, so a build in another worktree never reads a half-written card
          writeFileSync(`${cached}.${process.pid}`, jpg);
          renameSync(`${cached}.${process.pid}`, cached);
        } else plain += 1;
      }
      writeFileSync(join(out, `${id}.jpg`), jpg);
      bytes += jpg.length;
    }
  };
  await Promise.all(Array.from({ length: PARALLEL }, worker));
  return { cards: entries.length, rendered, plain, bytes, ms: Date.now() - t0 };
}
