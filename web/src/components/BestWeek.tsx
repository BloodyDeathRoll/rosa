import { useEffect, useRef, useState } from "preact/hooks";
import { fetchBest, type BestWeek as Best, type BestLevel } from "../api";
import { isDesk } from "../desk";
import { dayLabel, dayNum, todayIn } from "../format";
import { fmtRange, useUnits } from "../units";

/** "Best spots this week" - the home page's top section (docs/UI.md): the five best
    spots worldwide per surfer level, ranked once a day by the pipeline (best.json),
    pinned on a world map. The level shows in the URL (?level=pro) so a list can be shared. */

const LEVELS: BestLevel[] = ["beginner", "intermediate", "expert", "pro"];
const NAME: Record<BestLevel, string> = {
  beginner: "Beginner",
  intermediate: "Intermediate",
  expert: "Expert",
  pro: "Pro",
};

// Web Mercator world at z2 (4 x 4 Esri tiles, 1024 px), cropped to the surfable latitudes
const WORLD = 1024;
const toPx = (lat: number, lon: number): [number, number] => {
  const r = (lat * Math.PI) / 180;
  return [((lon + 180) / 360) * WORLD, ((1 - Math.log(Math.tan(r) + 1 / Math.cos(r)) / Math.PI) / 2) * WORLD];
};
const Y_N = toPx(68, 0)[1];
const Y_S = toPx(-58, 0)[1];
// three copies side by side, so a map zoomed past the world's width wraps across the date line
const TILES = Array.from({ length: 48 }, (_, i) => [(i % 12) - 4, Math.floor(i / 12)] as const);

/** Circular mean longitude: the middle of a list that may straddle the date line. */
const midLon = (lons: number[]) => {
  const r = lons.map((l) => (l * Math.PI) / 180);
  const s = r.reduce((a, x) => a + Math.sin(x), 0);
  const c = r.reduce((a, x) => a + Math.cos(x), 0);
  return lons.length ? (Math.atan2(s, c) * 180) / Math.PI : 0;
};

const fromUrl = (): BestLevel => {
  const l = new URLSearchParams(location.search).get("level") as BestLevel | null;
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
  const [desk, setDesk] = useState(isDesk);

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
      if (mapRef.current) setW(mapRef.current.clientWidth);
    };
    measure();
    addEventListener("resize", measure);
    return () => removeEventListener("resize", measure);
  }, [best !== null]);

  if (!best) return null;
  const list = best.levels[level];
  if (!list) return null;

  // phone: the map runs edge to edge with the title and tabs over its top, so the
  // drawn band starts below them
  const H = desk ? 380 : 340;
  const PAD = desk ? 0 : 96;
  // the file is a day old by evening: a spot whose best day has passed drops off
  const live = (l: BestLevel) => (best.levels[l]?.spots ?? []).filter((s) => s.date >= todayIn(s.tz));
  const shown = live(level);
  const others = LEVELS.filter((l) => l !== level).flatMap(live);
  const K = Math.max(w / WORLD, (H - PAD) / (Y_S - Y_N));
  const span = WORLD * K; // the world's width on screen
  // zoomed past the world's width (a phone), the map centres on this level's spots
  const wraps = span > w + 1;
  const ox = wraps ? w / 2 - toPx(0, midLon(shown.map((s) => s.lon)))[0] * K : (w - span) / 2;
  const oy = PAD - Y_N * K - ((Y_S - Y_N) * K - (H - PAD)) / 2;
  const at = (lat: number, lon: number) => {
    const [x, y] = toPx(lat, lon);
    let left = x * K + ox;
    while (wraps && left < 0) left += span;
    while (wraps && left > w) left -= span;
    return `left:${left}px;top:${y * K + oy}px`;
  };

  const pick = (l: BestLevel) => {
    setLevel(l);
    history.replaceState(null, "", l === "beginner" ? location.pathname : `${location.pathname}?level=${l}`);
  };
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
        <div class="bw-map" ref={mapRef} style={`height:${H}px`}>
          {w > 0 && (
            <>
              <div
                class="bw-world"
                style={`transform:translate(${ox}px,${oy}px) scale(${K})`}
                aria-hidden="true"
              >
                {TILES.map(([x, y]) => (
                  <img
                    key={`${x}-${y}`}
                    src={`https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/2/${y}/${(x + 4) % 4}`}
                    style={`left:${x * 256}px;top:${y * 256}px`}
                    width={256}
                    height={256}
                    alt=""
                  />
                ))}
              </div>
              {others.map((s) => (
                <span key={`${s.id}-dot`} class="bw-dot" style={at(s.lat, s.lon)} aria-hidden="true" />
              ))}
              {shown.map((s, i) => (
                <a key={s.id} class="bw-pin" href={`/spot/${s.id}`} style={at(s.lat, s.lon)} aria-label={`${i + 1}. ${s.name}`}>
                  {i + 1}
                </a>
              ))}
            </>
          )}
          <span class="bw-attr">Imagery © Esri</span>
        </div>
        <div class="bw-list">
          {shown.length === 0 && (
            <p class="bw-none">No {NAME[level].toLowerCase()}-size surf anywhere this week.</p>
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
