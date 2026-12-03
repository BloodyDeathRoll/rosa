/** A spot's break facts and its short Q&A, worded once for two readers: the spot
    page shows them to people, and scripts/prerender.mjs bakes them into the spot
    shell for crawlers and answer engines (units = null prints both systems). */

import { WORD } from "./conditions";
import { cardinal } from "./format";
import { fmtClock, sunTimes } from "./sun";
import { fmtRange, fmtTemp, type Units } from "./units";
import type { Bucket, DayEntry, HourEntry, SpotPayload } from "./types";

const M: Units = { height: "m", temp: "c" };
const FT: Units = { height: "ft", temp: "f" };

const surf = (h: [number, number], u: Units | null) =>
  u ? fmtRange(h, u) : `${fmtRange(h, M)} (${fmtRange(h, FT)})`;
const temp = (c: number, u: Units | null) => (u ? fmtTemp(c, u) : `${fmtTemp(c, M)} (${fmtTemp(c, FT)})`);
const rated = (r: number, b: Bucket) => `${r}/100, ${WORD[b]}`;
const deg = (d: number) => `${cardinal(d)} (${Math.round(d)}°)`;

export const dayName = (date: string) =>
  new Date(`${date}T12:00:00Z`).toLocaleDateString("en-GB", {
    weekday: "short",
    day: "numeric",
    month: "short",
    timeZone: "UTC",
  });

/** Minutes-of-day (spot-local) of an hourly slot's start, e.g. "…T03:00" → 180. */
const slotStartMin = (h: HourEntry) => Number(h.t.slice(11, 13)) * 60 + Number(h.t.slice(14, 16));

/** Top three GOOD-or-better slots of the selected day, chronological - restricted
    to slots that begin in daylight (first light → last light), so we never call a
    pre-dawn or post-dusk hour a "best session". Bounds are minutes-of-day, spot-local. */
export function sessionChips(dayHours: HourEntry[], firstLightMin: number, lastLightMin: number): HourEntry[] {
  return dayHours
    .filter((h) => h.rating >= 50)
    .filter((h) => {
      const m = slotStartMin(h);
      return m >= firstLightMin && m < lastLightMin;
    })
    .sort((a, b) => b.rating - a.rating || b.h_mid - a.h_mid)
    .slice(0, 3)
    .sort((a, b) => (a.t < b.t ? -1 : 1));
}

/** One date's hours and its daylight bounds (minutes-of-day, spot-local) from the spot's own sun times. */
function daylight(data: SpotPayload, date: string): [HourEntry[], number, number] {
  const sun = sunTimes(new Date(`${date}T12:00:00Z`), data.spot.lat, data.spot.lon);
  const toMin = (d: Date) => {
    const [hh, mm] = fmtClock(d, data.spot.timezone).split(":");
    return Number(hh) * 60 + Number(mm);
  };
  return [data.hours.filter((h) => h.t.startsWith(date)), toMin(sun.firstLight), toMin(sun.lastLight)];
}

/** sessionChips for one date, daylight from the spot's own sun times. */
export function bestSessions(data: SpotPayload, date: string): HourEntry[] {
  return sessionChips(...daylight(data, date));
}

export const LEVELS = ["Beginner", "Intermediate", "Expert", "Pro"] as const;
export type LevelRange = [lo: number, hi: number];
export const levelText = ([lo, hi]: LevelRange) => (lo === hi ? LEVELS[lo]! : `${LEVELS[lo]} to ${LEVELS[hi]}`);

// surf height (m) where Intermediate, Expert and Pro start: first values (2026-12-03), the owner's to tune; period is not read
const LEVEL_FROM_M = [1.0, 1.8, 3.0];

/** The surfer one day asks for: each daylight hour's surf height against the
    cut-offs, from the day's smallest hour to its biggest. The break sets the
    floor - its own level where the spot DB holds one, else Intermediate for
    anything but a beach break. Null when the day has no daylight hour, and for a
    payload published before it named the break type. */
export function dayLevel(data: SpotPayload, date: string): LevelRange | null {
  if (!data.spot.break_type) return null;
  const [hours, first, last] = daylight(data, date);
  const lit = hours.filter((h) => {
    const m = slotStartMin(h);
    return m >= first && m < last;
  });
  if (!lit.length) return null;
  const bt = data.spot.break_type;
  const floor = data.spot.level?.range[0] ?? (bt === "beach" ? 0 : 1);
  const of = (h: HourEntry) => Math.max(floor, LEVEL_FROM_M.filter((m) => h.h_mid >= m).length);
  const all = lit.map(of);
  return [Math.min(...all), Math.max(...all)];
}

/** Label/value rows: which way the break faces, its swell window, its offshore
    wind, and the best tide where local knowledge set one. Null until the payload
    carries the geometry. */
export function breakFacts(spot: SpotPayload["spot"]): [string, string][] | null {
  const { shore_normal: faces, swell_window: win, offshore_direction: off } = spot;
  if (faces == null || win == null || off == null) return null;
  return [
    ["Faces", deg(faces)],
    ["Swell window", `${cardinal(win[0])} to ${cardinal(win[1])} (${Math.round(win[0])}-${Math.round(win[1])}°)`],
    ["Offshore wind", `from ${deg(off)}`],
    ...(spot.tide_best ? [["Best tide", spot.tide_best] as [string, string]] : []),
  ];
}

function factsSentence(spot: SpotPayload["spot"]): string | null {
  const { shore_normal: faces, swell_window: win, offshore_direction: off } = spot;
  if (faces == null || win == null || off == null) return null;
  return (
    `${spot.name} faces ${deg(faces)}. It picks up swell from ${cardinal(win[0])} to ${cardinal(win[1])} ` +
    `(${Math.round(win[0])}-${Math.round(win[1])}°). The offshore wind blows from ${deg(off)}.` +
    (spot.tide_best ? ` Best on a ${spot.tide_best} tide.` : "")
  );
}

/** What the app draws each answer from, beside its text: today's entry and its
    best sessions, the week and its best day, the water, or a mark that the answer
    repeats the break card. The prerendered shell prints only the question and the text. */
export type QAExtra =
  | { kind: "today"; day: DayEntry; sessions: HourEntry[] }
  | { kind: "week"; days: DayEntry[]; best: DayEntry }
  | { kind: "break" }
  | { kind: "level"; range: LevelRange; why: [string, string][] }
  | { kind: "water"; sst: number; wetsuit: string | null };
export type QA = [q: string, a: string, extra?: QAExtra];

/** The spot's questions and answers. `today` is the spot-local date the answers
    speak from: the wall clock in the app, the run's own hour in a prerendered shell. */
export function spotQA(data: SpotPayload, today: string, units: Units | null): QA[] {
  const name = data.spot.name;
  const qa: QA[] = [];
  const from = Math.max(0, data.days.findIndex((d) => d.date >= today));
  const week = data.days.slice(from, from + 7);
  const day = week[0];
  if (day && day.date === today) {
    const s = bestSessions(data, today);
    qa.push([
      `Is ${name} good for surfing today?`,
      `Today peaks at ${surf(day.h_max, units)}, rated ${rated(day.rating_max, day.bucket)}. ` +
        (s.length
          ? `Best sessions: ${s.map((h) => `${h.t.slice(11, 16)} (${surf(h.h, units)}, ${rated(h.rating, h.bucket)})`).join(", ")}.`
          : "No Good-or-better session in daylight today."),
      { kind: "today", day, sessions: s },
    ]);
  }
  if (week.length) {
    const best = week.reduce((a, d) => (d.rating_max > a.rating_max ? d : a));
    qa.push([
      `When is the best day to surf ${name} this week?`,
      `${dayName(best.date)}: up to ${surf(best.h_max, units)}, rated ${rated(best.rating_max, best.bucket)}.`,
      { kind: "week", days: week, best },
    ]);
  }
  const facts = factsSentence(data.spot);
  if (facts) qa.push([`What swell and wind work at ${name}?`, facts, { kind: "break" }]);
  const level = data.spot.level;
  if (level) {
    qa.push([
      `What level of surfer is ${name} for?`,
      `${name} is for ${levelText(level.range)} surfers. ${level.why.map(([k, v]) => `${k}: ${v}.`).join(" ")}`,
      { kind: "level", ...level },
    ]);
  }
  const cur = data.current;
  if (cur.sst != null) {
    qa.push([
      `What is the water temperature at ${name}?`,
      `${temp(cur.sst, units)}${cur.wetsuit ? `, ${cur.wetsuit}` : ""}.`,
      { kind: "water", sst: cur.sst, wetsuit: cur.wetsuit },
    ]);
  }
  return qa;
}
