import { describe, expect, it } from "vitest";
import { breakFacts, dayLevel, levelText, spotQA } from "../spotFacts";
import type { SpotPayload } from "../types";
import payload from "./fixtures/bondi-beach.json";

/** The break facts and the Q&A are worded once (src/spotFacts.ts) for the spot page
    and for the prerendered shell search engines read - these pin the words. */

const data = payload as unknown as SpotPayload;
const TODAY = "2026-09-28"; // the fixture's first day
const withGeometry: SpotPayload = {
  ...data,
  spot: { ...data.spot, shore_normal: 135, swell_window: [300, 60], offshore_direction: 315, tide_best: "mid" },
};

describe("spotFacts", () => {
  it("has no break facts until the payload carries the geometry", () => {
    expect(breakFacts(data.spot)).toBeNull();
    expect(spotQA(data, TODAY, null).map(([q]) => q)).toEqual([
      "Is Bondi Beach good for surfing today?",
      "When is the best day to surf Bondi Beach this week?",
      "What is the water temperature at Bondi Beach?",
    ]);
  });

  it("words the break from its angles, a window through north included", () => {
    expect(breakFacts(withGeometry.spot)).toEqual([
      ["Faces", "SE (135°)"],
      ["Swell window", "WNW to ENE (300-60°)"],
      ["Offshore wind", "from NW (315°)"],
      ["Best tide", "mid"],
    ]);
    const facts = spotQA(withGeometry, TODAY, null).find(([q]) => q.startsWith("What swell and wind"));
    expect(facts?.[1]).toBe(
      "Bondi Beach faces SE (135°). It picks up swell from WNW to ENE (300-60°). The offshore wind blows from NW (315°). Best on a mid tide.",
    );
  });

  it("answers from the day entries: today's peak, the week's best day, the water", () => {
    const qa = spotQA(data, TODAY, null);
    expect(qa[0]?.[1]).toMatch(/^Today peaks at 0\.8-1\.1 m \(3-4 ft\), rated 57\/100, Good\. /);
    // "Sep" or "Sept": the short month is the runtime's (ICU version)
    expect(qa[1]?.[1]).toMatch(/^Wed 30 Sept?: up to 1\.0-1\.5 m \(3-5 ft\), rated 100\/100, Epic\.$/);
    expect(qa[2]?.[1]).toBe("19°C (66°F), 3/2.");
    // one unit system in the app
    expect(spotQA(data, TODAY, { height: "m", temp: "c" })[1]?.[1]).toMatch(/: up to 1\.0-1\.5 m, rated 100\/100, Epic\.$/);
  });

  it("levels a day by its daylight surf, floored by the break", () => {
    // payloads published before the break type was: no level at all
    expect(dayLevel(data, TODAY)).toBeNull();
    const at = (spot: Partial<SpotPayload["spot"]>, date: string) => dayLevel({ ...data, spot: { ...data.spot, ...spot } }, date);
    const level = (m: number) => [1.0, 1.8, 3.0].filter((c) => m >= c).length;
    for (const { date } of data.days.slice(0, 7)) {
      // the range holds the midday slot's level and never leaves the day's own hours
      const day = data.hours.filter((h) => h.t.startsWith(date));
      const all = day.map((h) => level(h.h_mid));
      const noon = level(day.find((h) => h.t.slice(11, 13) === "12")!.h_mid);
      const [lo, hi] = at({ break_type: "beach" }, date)!;
      expect(lo).toBeGreaterThanOrEqual(Math.min(...all));
      expect(hi).toBeLessThanOrEqual(Math.max(...all));
      expect(lo <= noon && noon <= hi).toBe(true);
      // a reef is never a beginner's wave; a break with its own level starts there
      expect(at({ break_type: "reef" }, date)![0]).toBeGreaterThanOrEqual(1);
      expect(at({ break_type: "beach", level: { range: [2, 3], why: [] } }, date)![0]).toBeGreaterThanOrEqual(2);
    }
    expect(levelText([1, 1])).toBe("Intermediate");
    expect(levelText([0, 2])).toBe("Beginner to Expert");
  });

  it("answers the level question from the break's own level and its reasons", () => {
    const rippy: SpotPayload = {
      ...data,
      spot: { ...data.spot, level: { range: [1, 2], why: [["Break", "Beach break"], ["Hazards", "Dangerous rip currents"]] } },
    };
    expect(spotQA(rippy, TODAY, null).find(([q]) => q.startsWith("What level"))?.slice(0, 2)).toEqual([
      "What level of surfer is Bondi Beach for?",
      "Bondi Beach is for Intermediate to Expert surfers. Break: Beach break. Hazards: Dangerous rip currents.",
    ]);
  });

  it("skips the today question when the payload no longer covers today", () => {
    expect(spotQA(data, "2026-09-27", null)[0]?.[0]).toBe("When is the best day to surf Bondi Beach this week?");
  });
});
