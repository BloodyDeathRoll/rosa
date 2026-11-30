import { useEffect, useMemo, useState } from "preact/hooks";
import { fetchIndex } from "../api";
import { ratingVar } from "../conditions";
import { useFavorites } from "../favorites";
import { splitName } from "../format";
import { ABOUT_TITLES } from "../seo";
import { ACCOUNT_EVENT, profile, type Profile } from "../session";
import { TAB_ROUTES, type Tab } from "../tabs";
import { fmtRange, useUnits } from "../units";
import type { IndexEntry } from "../types";
import { SearchIcon, UserIcon } from "./icons";
import { ShareButton, SocialLinks } from "./parts";
import { shoreBreak, swimVar } from "../lib/swim";
import { useMode } from "../mode";
import { useSwimView } from "../swimData";

/** One favorite in the ticker, read for a swimmer: swim colour, shore break. */
function SwimTick({ id, e }: { id: string; e: IndexEntry }) {
  const units = useUnits();
  const [sv, ref] = useSwimView(id, true);
  const brk = sv ? shoreBreak(sv.brkM, units.height === "ft") : null;
  return (
    <a class="desk-tick" href={`/spot/${id}`} ref={ref}>
      <i
        style={`background:${sv && !sv.rocky ? swimVar(sv.bucket) : "var(--swim-none)"}`}
        aria-hidden="true"
      />
      <span>{splitName(e.name).name}</span>
      <b class="tabular">{brk ? `${brk.n} ${brk.unit}` : "…"}</b>
    </a>
  );
}

const NAV: { tab: Tab; label: string }[] = [
  { tab: "today", label: "Today" },
  { tab: "spots", label: "Spots" },
  { tab: "map", label: "Map" },
  { tab: "charts", label: "Charts" },
];

/** Wide-screen chrome (styles.css DESKTOP block; `display: none` on phones):
    brand, the four sections as text links, a search field, socials, share and the
    account avatar on one row, and under it a ticker of your favorites - name, today's
    range, tier dot - so a glance at any page answers "where?" before a click.
    Profile has no link of its own: the avatar is the way in, as on Surfline. */
export function DesktopBar({ active }: { active: Tab | null }) {
  const [index, setIndex] = useState<Record<string, IndexEntry> | null>(null);
  const [who, setWho] = useState<Profile | null>(profile);
  const [favs] = useFavorites();
  const units = useUnits();
  const mode = useMode();

  useEffect(() => {
    let disposed = false;
    fetchIndex().then(
      (idx) => {
        if (!disposed) setIndex(idx.spots);
      },
      () => undefined
    );
    const onAccount = () => setWho(profile());
    addEventListener(ACCOUNT_EVENT, onAccount);
    return () => {
      disposed = true;
      removeEventListener(ACCOUNT_EVENT, onAccount);
    };
  }, []);

  // north to south, the app's order for any list of spots
  const ticker = useMemo(
    () =>
      index
        ? favs
            .filter((id) => index[id])
            .map((id) => [id, index[id]!] as const)
            .sort(([, a], [, b]) => b.lat - a.lat)
        : [],
    [index, favs]
  );

  return (
    <header class="desk-bar">
      <div class="desk-bar-row">
        <a class="brand" href="/" aria-label="Rosa home">
          <span class="brand-mark" role="img" aria-label="Rosa" />
          <span class="brand-word">
            rosa<span class="brand-dot" aria-hidden="true" />
          </span>
        </a>
        <nav class="desk-nav" aria-label="Main">
          {NAV.map(({ tab, label }) => (
            <a
              key={tab}
              href={TAB_ROUTES[tab]}
              class={active === tab ? "on" : ""}
              aria-current={active === tab ? "page" : undefined}
            >
              {label}
            </a>
          ))}
        </nav>
        <a class="desk-search" href="/search">
          <SearchIcon size={16} stroke={1.5} />
          <span>Search spots or regions</span>
        </a>
        <SocialLinks class="desk-socials" />
        <ShareButton class="desk-share" />
        <a
          class={`desk-account${active === "settings" ? " on" : ""}`}
          href={TAB_ROUTES.settings}
          aria-label="Profile"
          aria-current={active === "settings" ? "page" : undefined}
        >
          {who?.picture ? (
            <img src={who.picture} alt="" width="36" height="36" referrerpolicy="no-referrer" />
          ) : (
            <UserIcon size={20} />
          )}
        </a>
      </div>
      {ticker.length > 0 && (
        <div class="desk-ticker">
          <div class="desk-ticker-row">
            <span class="desk-ticker-label">Your spots</span>
            {ticker.map(([id, e]) => mode === "swim" ? (
              <SwimTick key={id} id={id} e={e} />
            ) : (
              <a key={id} class="desk-tick" href={`/spot/${id}`}>
                <i style={`background:${ratingVar(e.bucket)}`} aria-hidden="true" />
                <span>{splitName(e.name).name}</span>
                <b class="tabular">{fmtRange(e.h, units)}</b>
              </a>
            ))}
          </div>
        </div>
      )}
    </header>
  );
}

/** Wide-screen footer (styles.css DESKTOP block; `display: none` on phones): the
    About pages Profile lists, as small text links, and the copyright line. Pinned
    to the bottom of the viewport on every screen. */
export function DesktopFooter() {
  return (
    <footer class="desk-foot">
      <nav class="desk-foot-row" aria-label="About Rosa">
        <a href="/regions">All regions</a>
        {Object.entries(ABOUT_TITLES).map(([doc, title]) => (
          <a key={doc} href={`/about/${doc}`}>
            {title}
          </a>
        ))}
        <span>© {new Date().getFullYear()} Rosa. All rights reserved.</span>
      </nav>
    </footer>
  );
}
