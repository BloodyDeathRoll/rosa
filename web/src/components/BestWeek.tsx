import { useEffect, useRef, useState } from "preact/hooks";
import { fetchBest, type BestWeek as Best, type BestLevel } from "../api";
import { isDesk } from "../desk";
import { dayLabel, dayNum, todayIn } from "../format";
import { fmtRange, useUnits } from "../units";
import { loadMaplibre } from "../maplibre";
import { ATTRIBUTION, STYLE_URLS } from "../pages/MapPage";
import type { Map as MLMap } from "maplibre-gl";

/** "Best spots this week" - the home page's top section (docs/UI.md): the five best
    spots worldwide per surfer level, ranked once a day by the pipeline (best.json),
    pinned on a world map (the Map tab's basemap, drawn still: this component owns the
    view and the pins). The level shows in the URL (?level=pro) so a list can be shared. */

const LEVELS: BestLevel[] = ["beginner", "intermediate", "expert", "pro"];
const NAME: Record<BestLevel, string> = {
  beginner: "Beginner",
  intermediate: "Intermediate",
  expert: "Expert",
  pro: "Pro",
};

// Web Mercator world, 1024 px wide (maplibre zoom 1), cropped to the surfable latitudes
const WORLD = 1024;
const toPx = (lat: number, lon: number): [number, number] => {
  const r = (lat * Math.PI) / 180;
  return [((lon + 180) / 360) * WORLD, ((1 - Math.log(Math.tan(r) + 1 / Math.cos(r)) / Math.PI) / 2) * WORLD];
};
const Y_N = toPx(68, 0)[1];
const Y_S = toPx(-58, 0)[1];
const MAX_ZOOM = 8; // phone +/-: 1x to 8x over the fitted world
const TITLE_H = 44; // phone: the title's row above the map (.best-week h2 in styles.css)

/** Circular mean longitude: the middle of a list that may straddle the date line. */
const midLon = (lons: number[]) => {
  const r = lons.map((l) => (l * Math.PI) / 180);
  const s = r.reduce((a, x) => a + Math.sin(x), 0);
  const c = r.reduce((a, x) => a + Math.cos(x), 0);
  return lons.length ? (Math.atan2(s, c) * 180) / Math.PI : 0;
};

// a shared ?level= link wins; otherwise the level this device last picked
const LEVEL_KEY = "rosa.bestLevel";
const stored = (): string | null => {
  try {
    return localStorage.getItem(LEVEL_KEY);
  } catch {
    return null;
  }
};
const fromUrl = (): BestLevel => {
  const l = (new URLSearchParams(location.search).get("level") ?? stored()) as BestLevel | null;
  return l && LEVELS.includes(l) ? l : "beginner";
};

function Glyph({ level }: { level: BestLevel }) {
  const n = LEVELS.indexOf(level);
  return (
    <span class="lvl-glyph" aria-hidden="true">
      {LEVELS.map((_, i) => (
        <i key={i} class={i <= n ? "on" : ""} />
      ))}
    </span>
  );
}

export function BestWeek() {
  const units = useUnits();
  const [best, setBest] = useState<Best | null>(null);
  const [level, setLevel] = useState<BestLevel>(fromUrl);
  const mapRef = useRef<HTMLDivElement>(null);
  const [w, setW] = useState(0);
  // the initial containing block: the small viewport, steady while a phone's URL bar slides
  const [vh, setVh] = useState(() => document.documentElement.clientHeight);
  const [desk, setDesk] = useState(isDesk);
  const [zoom, setZoom] = useState(1);
  // view centre in z2 world px while zoomed (null = fitted to the level's spots)
  const [centre, setCentre] = useState<[number, number] | null>(null);
  const drag = useRef<{ x: number; y: number; c: [number, number]; moved: boolean } | null>(null);
  const dragged = useRef(false); // the click that ends a drag must not open the pin it started on
  const glRef = useRef<HTMLDivElement>(null);
  const [map, setMap] = useState<MLMap | null>(null);
  const view = useRef<{ center: [number, number]; zoom: number } | null>(null);

  useEffect(() => {
    let disposed = false;
    fetchBest().then(
      (b) => !disposed && setBest(b),
      () => {}, // not published yet: the section simply stays away
    );
    return () => {
      disposed = true;
    };
  }, []);

  useEffect(() => {
    const measure = () => {
      setDesk(isDesk());
      setVh(document.documentElement.clientHeight);
      if (mapRef.current) setW(mapRef.current.clientWidth);
    };
    measure();
    addEventListener("resize", measure);
    return () => removeEventListener("resize", measure);
  }, [best !== null]);

  // maplibre only draws the basemap: loaded once the section has data, never on first paint
  useEffect(() => {
    if (!best) return;
    let live = true;
    let m: MLMap | null = null;
    void Promise.all([loadMaplibre(), import("maplibre-gl/dist/maplibre-gl.css")]).then(([ml]) => {
      if (!live || !glRef.current) return;
      m = new ml.Map({
        container: glRef.current,
        style: STYLE_URLS[document.documentElement.dataset.theme === "dark" ? "dark" : "light"],
        ...(view.current ?? { center: [0, 0], zoom: 0 }),
        interactive: false,
        attributionControl: false, // credited in plain text (.bw-attr)
      });
      setMap(m);
    });
    return () => {
      live = false;
      m?.remove();
    };
  }, [best !== null]);

  // every render: the basemap follows the view computed below
  useEffect(() => {
    if (map && view.current) map.jumpTo(view.current);
  });

  if (!best) return null;
  const list = best.levels[level];
  if (!list) return null;

  // phone: the title sits above the map and the two together are a third of the screen's
  // height; the map runs edge to edge with the tabs over its top, so the drawn band
  // starts below them
  const H = desk ? 380 : Math.round(vh / 3) - TITLE_H;
  const PAD = desk ? 0 : 50;
  // the file is a day old by evening: a spot whose best day has passed drops off
  const live = (l: BestLevel) => (best.levels[l]?.spots ?? []).filter((s) => s.date >= todayIn(s.tz));
  const shown = live(level);
  const others = LEVELS.filter((l) => l !== level).flatMap(live);
  const z = desk ? 1 : zoom;
  const K = Math.max(w / WORLD, (H - PAD) / (Y_S - Y_N)) * z;
  const span = WORLD * K; // the world's width on screen
  // zoomed past the world's width (a phone), the map centres on this level's spots
  const wraps = span > w + 1;
  const [cx, cy] =
    z > 1 && centre
      ? centre
      : [wraps ? toPx(0, midLon(shown.map((s) => s.lon)))[0] : WORLD / 2, (Y_N + Y_S) / 2];
  const ox = w / 2 - cx * K;
  // the view centre sits at the drawn band's middle at every zoom
  const oy = (H + PAD) / 2 - cy * K;
  // the same view for maplibre: its centre is the box's centre, its zoom 0 is a 512 px world
  const my = Math.PI * (1 - (2 * (H / 2 - oy)) / K / WORLD);
  view.current = {
    center: [((w / 2 - ox) / K / WORLD) * 360 - 180, (Math.atan(Math.sinh(my)) * 180) / Math.PI],
    zoom: Math.log2(2 * K),
  };

  const zoomTo = (next: number) => {
    // leaving 1x, the view centres on pin 1 so the first + lands on a spot
    if (zoom === 1 && shown[0]) setCentre(toPx(shown[0].lat, shown[0].lon));
    if (next === 1) setCentre(null);
    setZoom(next);
  };
  const onDown = (e: PointerEvent) => {
    if (!e.isPrimary) return; // a second finger must not move the view
    dragged.current = false;
    if (z > 1) drag.current = { x: e.clientX, y: e.clientY, c: [cx, cy], moved: false };
  };
  const onMove = (e: PointerEvent) => {
    const d = drag.current;
    if (!d || !e.isPrimary) return;
    const dx = e.clientX - d.x;
    const dy = e.clientY - d.y;
    if (!d.moved && Math.hypot(dx, dy) < 6) return; // a tap stays a tap, so a pin still opens
    d.moved = true;
    // the centre stays inside the surfable band; x is not wrapped here (tiles and pins
    // wrap themselves), so no tile remounts mid-drag at the date line
    setCentre([d.c[0] - dx / K, Math.min(Y_S, Math.max(Y_N, d.c[1] - dy / K))]);
  };
  const onUp = (e: PointerEvent) => {
    if (!e.isPrimary) return;
    dragged.current = drag.current?.moved ?? false;
    drag.current = null;
  };
  const at = (lat: number, lon: number) => {
    const [x, y] = toPx(lat, lon);
    let left = x * K + ox;
    while (wraps && left < 0) left += span;
    while (wraps && left > w) left -= span;
    return `left:${left}px;top:${y * K + oy}px`;
  };

  const pick = (l: BestLevel) => {
    setLevel(l);
    try {
      localStorage.setItem(LEVEL_KEY, l);
    } catch {
      // private window or blocked storage: the pick still holds for this visit
    }
    setZoom(1);
    setCentre(null);
    history.replaceState(null, "", l === "beginner" ? location.pathname : `${location.pathname}?level=${l}`);
  };
  const none = `No ${NAME[level].toLowerCase()}-size surf anywhere this week.`;
  const day = (date: string, tz: string) => {
    const label = dayLabel(date, todayIn(tz));
    return label === "Today" ? label : `${label} ${dayNum(date)}`;
  };

  return (
    <section class="best-week" aria-labelledby="best-week-title">
      <div class="bw-head">
        <h2 id="best-week-title">Best spots this week</h2>
        <div class="bw-tabs" role="tablist" aria-label="Surfer level">
          {LEVELS.map((l) => (
            <button
              key={l}
              type="button"
              role="tab"
              aria-selected={l === level}
              class={l === level ? "on" : ""}
              onClick={() => pick(l)}
            >
              <Glyph level={l} />
              {NAME[l]}
            </button>
          ))}
        </div>
      </div>
      <div class="bw-body">
        <div
          class="bw-map"
          ref={mapRef}
          style={`height:${H}px${z > 1 ? ";touch-action:none" : ""}`}
          onPointerDown={onDown}
          onPointerMove={onMove}
          onPointerUp={onUp}
          onPointerCancel={() => (drag.current = null)}
          onClickCapture={(e) => dragged.current && e.preventDefault()}
        >
          <div class="bw-world" ref={glRef} aria-hidden="true" />
          {w > 0 && (
            <>
              {others.map((s) => (
                <span key={`${s.id}-dot`} class="bw-dot" style={at(s.lat, s.lon)} aria-hidden="true" />
              ))}
              {shown.map((s, i) => (
                <a
                  key={s.id}
                  class="bw-pin"
                  href={`/spot/${s.id}`}
                  style={at(s.lat, s.lon)}
                  draggable={false}
                  aria-label={`${i + 1}. ${s.name}`}>
                  {i + 1}
                </a>
              ))}
            </>
          )}
          <div class="bw-zoom">
            <button type="button" aria-label="Zoom in" disabled={zoom >= MAX_ZOOM} onClick={() => zoomTo(zoom * 2)}>
              <svg viewBox="0 0 16 16" aria-hidden="true">
                <path d="M8 3v10M3 8h10" />
              </svg>
            </button>
            <button type="button" aria-label="Zoom out" disabled={zoom <= 1} onClick={() => zoomTo(zoom / 2)}>
              <svg viewBox="0 0 16 16" aria-hidden="true">
                <path d="M3 8h10" />
              </svg>
            </button>
          </div>
          {shown.length === 0 && <p class="bw-none bw-none-map">{none}</p>}
          <span class="bw-attr">{ATTRIBUTION}</span>
        </div>
        <div class="bw-list">
          {shown.length === 0 && (
            <p class="bw-none">{none}</p>
          )}
          {shown.map((s, i) => (
            <a key={s.id} href={`/spot/${s.id}`}>
              <span class="k">{i + 1}</span>
              <span class="nm">{s.name}</span>
              <span class="h tabular">{fmtRange(s.h, units)}</span>
              <span class="s">{s.region}</span>
              <span class="d">{day(s.date, s.tz)}</span>
            </a>
          ))}
          {list.ties > 1 && <span class="bw-tie">{list.ties} spots ranked the same</span>}
        </div>
      </div>
    </section>
  );
}
