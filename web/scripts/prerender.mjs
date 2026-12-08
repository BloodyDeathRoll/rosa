// Prerendered shells for crawlers (2026-09-12). Rosa is a static SPA; every
// screen has a real path since the hash router went, and Vercel serves the file
// written here for it (vercel-output.json). Each shell is dist/index.html with
// the <head> rewritten for that screen (title, description, canonical, Open
// Graph, JSON-LD) and crawlable text inside #app, which the app replaces on
// first render. Also writes sitemap.xml.
//
// Spot facts come from the published index (name, region, town, lat, lon),
// fetched from the data CDN so the shells match what the app shows; the local
// copy in public/data is the fallback. Since 2026-12-02 a spot shell also carries
// that cycle's forecast as text (today, the week, the break's facts, a short Q&A)
// when PRERENDER_FORECAST names a folder of published payloads - the VM rebuilds
// the shells after every cycle (deploy/oracle/publish.sh 3b), so the text is as
// fresh as the data. Without it (a workstation deploy) the shells carry no forecast.
//
// Keep the title/description wording in step with src/head.ts (spotHead) and
// src/seo.ts - the app sets the same values when it navigates.
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";

const SITE = "https://rosa.surf";
const DIST = "dist";
const DEFAULT_DESCRIPTION =
  "Free 16-day surf forecast, worldwide. Waves, wind and tide, updated four times a day.";

const esc = (s) =>
  String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

const env = Object.fromEntries(
  readFileSync(".env.production", "utf8")
    .split("\n")
    .map((l) => l.match(/^(VITE_\w+)=(.*)$/))
    .filter(Boolean)
    .map((m) => [m[1], m[2].trim()]),
);

async function loadIndex() {
  const base = env.VITE_DATA_BASE;
  if (base) {
    try {
      const r = await fetch(`${base}/data/index.json`, { signal: AbortSignal.timeout(20000) });
      if (r.ok) return (await r.json()).spots;
      console.warn(`prerender: ${base}/data/index.json -> ${r.status}, using public/data`);
    } catch (e) {
      console.warn(`prerender: index fetch failed (${e.message}), using public/data`);
    }
  }
  return JSON.parse(readFileSync("public/data/index.json", "utf8")).spots;
}

// Must run AFTER `vite build`: the service worker's precache manifest is computed
// from dist/ during that build, and these ~1,960 shells must never enter it.
// A fresh build empties dist/, so shells already present mean the order is wrong.
if (existsSync(join(DIST, "spot"))) throw new Error("prerender: dist/spot already exists - run after a fresh `vite build`, never before");
if (!existsSync(join(DIST, "sw.js"))) throw new Error("prerender: dist/sw.js missing - run after `vite build`");

const template = readFileSync(join(DIST, "index.html"), "utf8");
if (!template.includes("<!-- prerender:app-static -->")) throw new Error("prerender: index.html lost its static block");

/** dist/index.html with this screen's head and static body. */
function shell({ title, description = DEFAULT_DESCRIPTION, path, noindex = false, jsonLd = null, body, image = null }) {
  const url = SITE + path;
  let html = template;
  const set = (re, repl) => {
    if (!re.test(html)) throw new Error(`prerender: template lacks ${re}`);
    html = html.replace(re, repl);
  };
  set(/<title>[^<]*<\/title>/, `<title>${esc(title)}</title>`);
  set(/<meta\s+name="description"\s+content="[^"]*"\s*\/>/, `<meta name="description" content="${esc(description)}" />`);
  set(/<link rel="canonical" href="[^"]*" \/>/, `<link rel="canonical" href="${esc(url)}" />`);
  set(/<meta property="og:title" content="[^"]*" \/>/, `<meta property="og:title" content="${esc(title)}" />`);
  set(/<meta\s+property="og:description"\s+content="[^"]*"\s*\/>/, `<meta property="og:description" content="${esc(description)}" />`);
  set(/<meta property="og:url" content="[^"]*" \/>/, `<meta property="og:url" content="${esc(url)}" />`);
  set(/<meta name="twitter:title" content="[^"]*" \/>/, `<meta name="twitter:title" content="${esc(title)}" />`);
  set(/<meta\s+name="twitter:description"\s+content="[^"]*"\s*\/>/, `<meta name="twitter:description" content="${esc(description)}" />`);
  // a spot's own share card (scripts/og-cards.mjs); every other screen keeps og.jpg
  if (image) {
    set(/<meta property="og:image" content="[^"]*" \/>/, `<meta property="og:image" content="${esc(image.url)}" />`);
    set(/<meta property="og:image:alt" content="[^"]*" \/>/, `<meta property="og:image:alt" content="${esc(image.alt)}" />`);
    set(/<meta name="twitter:image" content="[^"]*" \/>/, `<meta name="twitter:image" content="${esc(image.url)}" />`);
  }
  // the WebSite graph belongs to the root only; a screen brings its own or none
  // id="ld-page" is what head.ts updates in place on hydration - without it the
  // app would append a second block beside this one
  set(
    /<script type="application\/ld\+json" id="ld-page">[\s\S]*?<\/script>/,
    jsonLd ? `<script type="application/ld+json" id="ld-page">${JSON.stringify({ "@context": "https://schema.org", ...jsonLd })}</script>` : "",
  );
  if (noindex) html = html.replace("</title>", `</title>\n    <meta name="robots" content="noindex, follow" />`);
  set(/<!-- prerender:app-static -->[\s\S]*<!-- \/prerender:app-static -->/, body);
  return html;
}

function write(rel, html) {
  const p = join(DIST, rel);
  mkdirSync(dirname(p), { recursive: true });
  writeFileSync(p, html);
}

const km = (a, b) => {
  const r = Math.PI / 180;
  const x = (b.lon - a.lon) * r * Math.cos(((a.lat + b.lat) / 2) * r);
  const y = (b.lat - a.lat) * r;
  return Math.sqrt(x * x + y * y) * 6371;
};

const M = { height: "m", temp: "c" };
const FT = { height: "ft", temp: "f" };
const surf = (h) => `${E.fmtRange(h, M)} (${E.fmtRange(h, FT)})`;
const rated = (r, b) => `${r}/100, ${E.WORD[b]}`;

/** Today's forecast and the week ahead (crawler-only text: the app shows the forecast
    itself), then the break's facts and the Q&A the spot page also shows
    (src/spotFacts.ts). Built from the spot's published payload. */
function forecastText(sp, fc) {
  const s = fc.spot;
  const cur = fc.current;
  const today = cur.t.slice(0, 10);
  const updated = new Date(fc.generated_at).toLocaleString("en-GB", {
    weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hourCycle: "h23", timeZone: s.timezone,
  }).replace(",", "");
  const sw = cur.swells.find((x) => x.in_window) ?? cur.swells[0];
  const swellLine = sw ? ` Swell ${E.fmtRange([sw.h, sw.h], M)} at ${Math.round(sw.peak_period ?? sw.period)} s from ${E.cardinal(sw.dir)}.` : "";
  const water = cur.sst != null ? ` Water ${E.fmtTemp(cur.sst, M)} (${E.fmtTemp(cur.sst, FT)})${cur.wetsuit ? `, ${esc(cur.wetsuit)}` : ""}.` : "";
  const sessions = E.bestSessions(fc, today).filter((h) => h.t >= cur.t);
  const week = fc.days.slice(0, 7);
  const facts = E.breakFacts(s);
  const qa = E.spotQA(fc, today, null);
  return `<h2>${esc(s.name)} surf report</h2>
        <p>Updated ${updated}, ${esc(s.name)} local time.</p>
        <p>At ${cur.t.slice(11, 16)}: ${surf(cur.h)}, ${esc(cur.phrase)}, rated ${rated(cur.rating, cur.bucket)}. Wind ${E.cardinal(cur.wind.dir)} ${E.fmtWind(cur.wind.kph, M)} km/h, ${cur.wind.class}.${swellLine}${water}</p>
        <p>${sessions.length ? `Best sessions left today: ${sessions.map((h) => `${h.t.slice(11, 16)} (${surf(h.h)}, ${rated(h.rating, h.bucket)})`).join(", ")}.` : "No Good-or-better session left in daylight today."}</p>
        <h2>${esc(s.name)} surf forecast, next 7 days</h2>
        <table>
          <thead><tr><th>Day</th><th>Surf</th><th>Best rating</th></tr></thead>
          <tbody>
          ${week.map((d) => `<tr><td>${E.dayName(d.date)}</td><td>${surf(d.h_max)}</td><td>${rated(d.rating_max, d.bucket)}</td></tr>`).join("\n          ")}
          </tbody>
        </table>
        ${facts ? `<h2>About the break</h2>
        <dl>
          ${facts.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join("\n          ")}
        </dl>` : ""}
        <h2>${esc(s.name)} surf questions</h2>
        ${qa.map(([q, a]) => `<h3>${esc(q)}</h3>\n        <p>${esc(a)}</p>`).join("\n        ")}`;
}

/** src/head.ts spotHead, in build-time form. */
function spotPage(id, sp, nearby, fc = null) {
  const where = [sp.town, sp.region].filter((s) => s && s !== sp.name).join(", ");
  const title = `${sp.name} surf forecast${where ? ` - ${where}` : ""} | Rosa`;
  const description = `Free 16-day surf forecast for ${sp.name}${where ? `, ${where}` : ""}: surf height, swell, wind, tide and water temperature, hour by hour, updated four times a day.`;
  const jsonLd = {
    "@type": "Place",
    name: sp.name,
    url: `${SITE}/spot/${id}`,
    geo: { "@type": "GeoCoordinates", latitude: sp.lat, longitude: sp.lon },
    ...(sp.region
      ? { address: { "@type": "PostalAddress", ...(sp.town ? { addressLocality: sp.town } : {}), addressRegion: sp.region } }
      : {}),
  };
  const body = `<main class="page seo-static">
        <h1>${esc(sp.name)} surf forecast</h1>
        <p>${esc(where ? `${sp.name}, ${where}.` : `${sp.name}.`)} ${sp.lat.toFixed(4)}, ${sp.lon.toFixed(4)}.${sp.region ? ` More spots in <a href="/region/${regionSlug(sp.region)}">${esc(sp.region)}</a>.` : ""}</p>
        <p>Free 16-day surf forecast for ${esc(sp.name)}: wave height, swell size, period and direction, wind speed and direction, tide and water temperature for every hour, updated four times a day from the NOAA GFS-Wave and ECMWF wave models. The rating formula is public - see <a href="/about/how">how it works</a> and <a href="/about/reading">reading the forecast</a>.</p>
        ${fc ? forecastText(sp, fc) : ""}
        ${
          nearby.length
            ? `<h2>Other surf spots near ${esc(sp.name)}</h2>
        <ul>
          ${nearby.map(([nid, n, d]) => `<li><a href="/spot/${nid}">${esc(n.name)}</a> - ${Math.round(d)} km</li>`).join("\n          ")}
        </ul>`
            : ""
        }
        <p><a href="/">Rosa - free surf forecast</a> · <a href="/map">Surf map</a> · <a href="/regions">All regions</a></p>
      </main>`;
  const image = { url: `${SITE}/og/spot/${id}.jpg`, alt: `${sp.name} surf forecast on Rosa` };
  return shell({ title, description, path: `/spot/${id}`, jsonLd, body, image });
}

const ABOUT = {
  how: ["How it works", "How Rosa turns NOAA and ECMWF wave models, coastal bathymetry and local wind into a surf rating for every spot - and why the formula is public."],
  reading: ["Reading the forecast", "What every number on a Rosa surf forecast means: surf height, swell, period, wind, tide, kJ, pressure, water temperature and the 0-100 rating."],
  terms: ["Terms of Use", "Terms of use for Rosa, the free surf forecast."],
  privacy: ["Privacy Policy", "How Rosa handles your data: what is stored, where, and how to opt out."],
  contact: ["Contact Us", "Get in touch with Rosa - report a spot, ask a question, suggest a break."],
};

const SCREENS = {
  map: ["Surf map - every spot, rated right now | Rosa", "Live surf map, worldwide. Tap a spot for its 16-day forecast.", false],
  charts: ["Swell charts - animated wave height and period | Rosa", "Animated swell charts for every ocean, 16 days out.", false],
  spots: ["Your spots | Rosa", DEFAULT_DESCRIPTION, true],
  search: ["Search spots | Rosa", DEFAULT_DESCRIPTION, true],
  settings: ["Profile | Rosa", DEFAULT_DESCRIPTION, true],
};

const spots = await loadIndex();
const ids = Object.keys(spots).sort();
if (ids.length < 100) throw new Error(`prerender: only ${ids.length} spots in the index`);

const E = await import("../dist-ssr/prerender-entry.js");
const { renderAbout, regionSlug } = E;

// PRERENDER_FORECAST: a folder of published spot payloads ({id}.json - data/out/spots
// on the VM). Each spot shell then carries that cycle's forecast as text.
const FORECAST = process.env.PRERENDER_FORECAST;
// A forecast older than this is not baked in: a spot that keeps failing its cycle
// would otherwise show search engines an old "today".
const FORECAST_MAX_AGE_H = 12;
let withForecast = 0;
// sitemap <lastmod> per spot: the baked-in forecast's time, the only part of a shell that changes
const lastmod = {};
const payload = (id) => {
  const p = FORECAST && join(FORECAST, `${id}.json`);
  if (!p || !existsSync(p)) return null;
  try {
    const fc = JSON.parse(readFileSync(p, "utf8"));
    return Date.now() - Date.parse(fc.generated_at) < FORECAST_MAX_AGE_H * 3600e3 ? fc : null;
  } catch {
    return null; // a torn payload costs this spot its forecast text, never the build
  }
};
// PRERENDER_ONLY: comma list of spot ids - write just those shells and stop (preview)
const ONLY = process.env.PRERENDER_ONLY?.split(",");

// spot shells, each linking its 8 nearest neighbours (crawl paths between spots)
const entries = ids.map((id) => [id, spots[id]]);
for (const [id, sp] of entries) {
  if (ONLY && !ONLY.includes(id)) continue;
  const nearby = entries
    .filter(([nid]) => nid !== id)
    .map(([nid, n]) => [nid, n, km(sp, n)])
    .sort((a, b) => a[2] - b[2])
    .slice(0, 8);
  let html;
  const fc = payload(id);
  try {
    html = spotPage(id, sp, nearby, fc);
    if (fc) {
      withForecast++;
      lastmod[`/spot/${id}`] = fc.generated_at;
    }
  } catch (e) {
    // an unexpected payload shape: ship the spot's plain shell and say so
    console.warn(`prerender: forecast text failed for ${id} (${e.message})`);
    html = spotPage(id, sp, nearby);
  }
  write(`spot/${id}.html`, html);
}
if (FORECAST) console.log(`prerender: forecast text on ${withForecast} of ${ONLY ? ONLY.length : ids.length} spot pages`);
if (ONLY) process.exit(0);

for (const [doc, [title, description]] of Object.entries(ABOUT)) {
  // the contact form reads the browser at render time and has no text worth
  // indexing - it gets the plain shell
  const body =
    doc === "contact"
      ? `<main class="page seo-static"><h1>${esc(title)}</h1><p>${esc(description)}</p><p><a href="/">Rosa - free surf forecast</a></p></main>`
      : renderAbout(doc);
  write(`about/${doc}.html`, shell({ title: `${title} | Rosa`, description, path: `/about/${doc}`, body }));
}

for (const [screen, [title, description, noindex]] of Object.entries(SCREENS)) {
  write(`${screen}.html`, shell({
    title,
    description,
    path: `/${screen}`,
    noindex,
    body: `<main class="page seo-static"><h1>${esc(title.replace(/ \| Rosa$/, ""))}</h1><p>${esc(description)}</p><p><a href="/">Rosa - free surf forecast</a></p></main>`,
  }));
}

// region shells (2026-11-30): /regions lists every region by country, /region/{slug}
// every spot in it north to south - so each spot page is a few links from the root
// (src/pages/RegionsPage.tsx renders the same lists in the app)
const regions = new Map(); // slug -> { name, country, spots: [id, entry][] }
for (const [id, sp] of entries) {
  if (!sp.region) continue;
  const slug = regionSlug(sp.region);
  const r = regions.get(slug) ?? { name: sp.region, country: sp.country ?? sp.region, spots: [] };
  r.spots.push([id, sp]);
  regions.set(slug, r);
}
const plural = (n) => `${n} spot${n === 1 ? "" : "s"}`;
for (const [slug, r] of regions) {
  r.spots.sort((a, b) => b[1].lat - a[1].lat);
  const n = r.spots.length;
  write(`region/${slug}.html`, shell({
    title: `${r.name} surf spots - forecasts for ${n} breaks | Rosa`,
    description: `Free 16-day surf forecasts for ${plural(n)} in ${r.name}: waves, wind and tide, updated four times a day.`,
    path: `/region/${slug}`,
    body: `<main class="page seo-static">
        <h1>${esc(r.name)} surf spots</h1>
        <p>Free 16-day surf forecasts for ${plural(n)} in ${esc(r.name)}, north to south.</p>
        <ul>
          ${r.spots.map(([id, sp]) => `<li><a href="/spot/${id}">${esc(sp.name)}</a>${sp.town && sp.town !== sp.name ? ` - ${esc(sp.town)}` : ""}</li>`).join("\n          ")}
        </ul>
        <p><a href="/regions">All regions</a> · <a href="/">Rosa - free surf forecast</a></p>
      </main>`,
  }));
}
const byCountry = new Map();
for (const [slug, r] of [...regions].sort((a, b) => a[1].name.localeCompare(b[1].name))) {
  byCountry.set(r.country, [...(byCountry.get(r.country) ?? []), [slug, r]]);
}
write("regions.html", shell({
  title: "Surf spots by region | Rosa",
  description: "Every surf spot Rosa forecasts, by country and region. Free 16-day forecasts: waves, wind and tide.",
  path: "/regions",
  body: `<main class="page seo-static">
        <h1>Surf spots by region</h1>
        ${[...byCountry].sort(([a], [b]) => a.localeCompare(b)).map(([country, rs]) => `<h2>${esc(country)}</h2>
        <ul>
          ${rs.map(([slug, r]) => `<li><a href="/region/${slug}">${esc(r.name)}</a> - ${plural(r.spots.length)}</li>`).join("\n          ")}
        </ul>`).join("\n        ")}
        <p><a href="/">Rosa - free surf forecast</a></p>
      </main>`,
}));

// sitemap: the public screens; personal ones (spots, search, settings) are noindex
const urls = [
  "/", "/map", "/charts", "/regions",
  ...Object.keys(ABOUT).map((d) => `/about/${d}`),
  ...[...regions.keys()].sort().map((s) => `/region/${s}`),
  ...ids.map((id) => `/spot/${id}`),
];
write(
  "sitemap.xml",
  `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${urls
    .map((u) => `  <url><loc>${esc(SITE + u)}</loc>${lastmod[u] ? `<lastmod>${esc(lastmod[u])}</lastmod>` : ""}</url>`)
    .join("\n")}\n</urlset>\n`,
);

// PRERENDER_SKIP_OG_CARDS=1: no share cards (CI - a cold fleet is ~16 min of Esri requests,
// past the job's timeout; the shells still point at /og/spot/{id}.jpg)
if (process.env.PRERENDER_SKIP_OG_CARDS) {
  console.log("prerender: share cards skipped (PRERENDER_SKIP_OG_CARDS)");
} else {
  const { writeCards } = await import("./og-cards.mjs");
  const og = await writeCards(entries, DIST);
  console.log(
    `prerender: ${og.cards} share cards (${og.rendered} rendered, ${og.cards - og.rendered} cached, ${og.plain} without imagery) in ${(og.ms / 1000).toFixed(1)} s, ${(og.bytes / 1e6).toFixed(1)} MB`,
  );
}
console.log(`prerender: ${ids.length} spot pages, ${regions.size} region pages, ${Object.keys(ABOUT).length} about pages, ${Object.keys(SCREENS).length} screens, sitemap ${urls.length} urls`);
