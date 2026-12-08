import { describe, expect, it } from "vitest";
import { cardWhere, escXml, fitLine, fitName, ogCardSvg, satBbox, textEm } from "../ogCard";
import { spotHead } from "../head";

const MARK = { d: "M0,0L10,10Z", viewBox: "0 0 762.6 828.1" };

describe("share card template", () => {
  it("escapes every XML-special character in names", () => {
    expect(escXml(`Chapman's <Pool> & "Co"`)).toBe("Chapman&apos;s &lt;Pool&gt; &amp; &quot;Co&quot;");
    const svg = ogCardSvg({ name: "A&B <x>", town: "O'Neill", region: "Q" }, MARK);
    expect(svg).toContain("A&amp;B &lt;x&gt;");
    expect(svg).toContain("O&apos;Neill, Q");
    expect(svg).not.toMatch(/<x>/);
  });

  it("keeps a short name on one line at full size", () => {
    expect(fitName("Beit Yanai")).toEqual({ size: 96, lines: ["Beit Yanai"] });
  });

  it("wraps or shrinks a long name into at most two lines that fit", () => {
    for (const name of ["Waikiki Beach Cape Disappointment", "Praia do Forte de São João da Barra Norte Extremo Sul"]) {
      const { size, lines } = fitName(name);
      expect(lines.length).toBeLessThanOrEqual(2);
      for (const l of lines) expect(textEm(l, true) * size).toBeLessThanOrEqual(1200 - 128);
    }
  });

  it("ellipsises a 'town, region' line too long for the card", () => {
    const long = "São João da Barra de Itapemirim Velha do Norte Extremo, Espirito Santo do Brasil";
    const fitted = fitLine(long, 38, false);
    expect(fitted.endsWith("…")).toBe(true);
    expect(textEm(fitted, false) * 38).toBeLessThanOrEqual(1200 - 128);
  });

  it("skips a town or region that repeats the name, like spotHead", () => {
    expect(cardWhere({ name: "Hobe Sound", town: "Hobe Sound", region: "South Florida" })).toBe("South Florida");
    expect(cardWhere({ name: "Þorlákshöfn" })).toBe("");
  });

  it("frames the satellite background on the spot, as wide as the app's card", () => {
    const [x0, y0, x1, y1] = satBbox(0, 0);
    expect(x0).toBeCloseTo(-x1);
    expect(y0).toBeCloseTo(-y1);
    expect(x1 - x0).toBeCloseTo(398 * 19.109257, 1); // 398 px of z13 tiles, in metres
    expect((x1 - x0) / (y1 - y0)).toBeCloseTo(1200 / 630);
    const [t0, , t1] = satBbox(0, 0, 0.75);
    expect(t1 - t0).toBeCloseTo(0.75 * (x1 - x0));
    // the corner of the Web Mercator square
    const [a, b, c, d] = satBbox(85.0511287798, 180);
    expect((a + c) / 2).toBeCloseTo(20037508.34, 1);
    expect((b + d) / 2).toBeCloseTo(20037508.34, 1);
  });

  it("credits the imagery only when the card carries it", () => {
    const sp = { name: "Beit Yanai", region: "Israel" };
    expect(ogCardSvg(sp, MARK, "Imagery © Esri")).toContain("Imagery © Esri</text>");
    expect(ogCardSvg(sp, MARK)).not.toContain("Imagery");
  });

  it("points a spot page's share image at its build-time card", () => {
    const h = spotHead({ id: "chapman-s-pool", name: "Chapman's Pool", region: "England South", lat: 50.6, lon: -2.06 });
    expect(h.image).toEqual({ url: "https://rosa.surf/og/spot/chapman-s-pool.jpg", alt: "Chapman's Pool surf forecast on Rosa" });
  });
});
