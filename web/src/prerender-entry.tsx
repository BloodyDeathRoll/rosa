/** Build-time entry (`vite build --ssr`, see scripts/prerender.mjs): renders the
    static About pages to HTML so the prerendered shells carry their real text
    for crawlers. Nothing here ships to the browser. */
import { render } from "preact-render-to-string";
import { AboutPage, type AboutDoc } from "./pages/AboutPage";

export function renderAbout(doc: AboutDoc): string {
  return render(<AboutPage doc={doc} />);
}

// the shells and the app slug regions the same way
export { regionSlug } from "./regions";

// the spot shells' forecast text speaks the app's words and units
export { WORD } from "./conditions";
export { cardinal } from "./format";
export { fmtRange, fmtTemp, fmtWind } from "./units";
export { bestSessions, breakFacts, dayName, spotQA } from "./spotFacts";

// the per-spot share card template, run by scripts/og-cards.mjs at build time
export { OG_CARD_VERSION, OG_H, OG_W, cardWhere, ogCardSvg, satBbox } from "./ogCard";
