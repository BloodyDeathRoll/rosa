/** Browse by region (2026-11-30): `/regions` lists every region by country,
    `/region/{slug}` lists that region's spots north to south. They exist so every
    spot page is a few links from the home page - Search Console showed 4,246 of
    5,232 sitemap URLs never crawled, and spot pages were reachable only through
    the sitemap and each other's 8 nearest neighbours. */
import { useEffect, useMemo, useState } from "preact/hooks";
import { fetchIndex } from "../api";
import { ChevronLeftIcon, ChevronRightIcon, MapPinIcon } from "../components/icons";
import { useFavorites } from "../favorites";
import { setHead } from "../head";
import { useMode } from "../mode";
import { regionsFrom, regionSlug } from "../regions";
import { signalReady } from "../splash";
import type { IndexEntry } from "../types";
import { setPendingArea } from "./MapPage";
import { ResultRow } from "./SearchPage";

type Entry = [string, IndexEntry];

function useIndex(): [Record<string, IndexEntry> | null, string | null] {
  const [index, setIndex] = useState<Record<string, IndexEntry> | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    fetchIndex()
      .then((i) => setIndex(i.spots), (e: Error) => setError(e.message))
      .finally(signalReady);
  }, []);
  return [index, error];
}

function TopBar({ title, back }: { title: string; back: string }) {
  return (
    <div class="spot-top">
      <a class="spot-back" href={back} aria-label="Back">
        <ChevronLeftIcon />
      </a>
      <h1 class="spot-top-name">{title}</h1>
    </div>
  );
}

export function RegionsPage() {
  const [index, error] = useIndex();
  // regions under their country, countries A-Z
  const byCountry = useMemo(() => {
    if (!index) return [];
    const country = new Map<string, string>();
    for (const e of Object.values(index)) if (e.region) country.set(e.region, e.country ?? e.region);
    const groups = new Map<string, ReturnType<typeof regionsFrom>>();
    for (const r of regionsFrom(index)) {
      const c = country.get(r.name) ?? r.name;
      groups.set(c, [...(groups.get(c) ?? []), r]);
    }
    return [...groups.entries()].sort(([a], [b]) => a.localeCompare(b));
  }, [index]);

  return (
    <main class="page region-page">
      <TopBar title="Surf spots by region" back="/" />
      {!index ? (
        <p class="state">{error ?? "Loading…"}</p>
      ) : (
        <div class="spots-page">
          {byCountry.map(([country, regions]) => (
            <div key={country}>
              <span class="eyebrow">{country}</span>
              <div class="spot-group-list">
                {regions.map((r) => (
                  <a key={r.name} class="spot-row-card plain area-row" href={`/region/${regionSlug(r.name)}`}>
                    <span class="mid">
                      <span class="spot-title">
                        <b>{r.name}</b>
                      </span>
                      <span class="line">
                        {r.count} spot{r.count === 1 ? "" : "s"}
                      </span>
                    </span>
                    <ChevronRightIcon size={16} />
                  </a>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}
    </main>
  );
}

export function RegionPage({ slug }: { slug: string }) {
  const [index, error] = useIndex();
  const [favs, onToggle] = useFavorites();
  const mode = useMode();
  const spots = useMemo<Entry[]>(
    () =>
      index
        ? Object.entries(index)
            .filter(([, e]) => e.region && regionSlug(e.region) === slug)
            .sort(([, a], [, b]) => b.lat - a.lat)
        : [],
    [index, slug]
  );
  const name = spots[0]?.[1].region;

  useEffect(() => {
    if (!name) return;
    setHead({
      title: `${name} surf spots - forecasts for ${spots.length} breaks | Rosa`,
      description: `Free 16-day surf forecasts for ${spots.length} surf spots in ${name}: waves, wind and tide, updated four times a day.`,
      path: `/region/${slug}`,
    });
  }, [name, slug, spots.length]);

  return (
    <main class="page region-page">
      <TopBar title={name ? `${name} surf spots` : "Surf spots"} back="/regions" />
      {!index ? (
        <p class="state">{error ?? "Loading…"}</p>
      ) : !name ? (
        <p class="state">No region here.</p>
      ) : (
        <div class="spots-page">
          <a class="spot-row-card plain area-row" href="/map" onClick={() => setPendingArea(name)}>
            <span class="area-pin">
              <MapPinIcon size={18} />
            </span>
            <span class="mid">
              <span class="spot-title">
                <b>{name}</b>
              </span>
              <span class="line">
                {spots.length} spot{spots.length === 1 ? "" : "s"} · view on map
              </span>
            </span>
            <ChevronRightIcon size={16} />
          </a>
          <div class="spot-group-list">
            {spots.map(([id, e]) => (
              <ResultRow key={id} id={id} entry={e} isFav={favs.includes(id)} onToggle={() => onToggle(id)} mode={mode} />
            ))}
          </div>
          <p class="search-empty">
            <a href="/regions">All regions</a>
          </p>
        </div>
      )}
    </main>
  );
}
