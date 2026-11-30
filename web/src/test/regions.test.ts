import { describe, expect, it } from "vitest";
import { regionSlug } from "../regions";
import { parseRoute, pathFor } from "../router";

describe("region pages", () => {
  it("slugs region names for /region/{slug}", () => {
    expect(regionSlug("Rio de Janeiro")).toBe("rio-de-janeiro");
    expect(regionSlug("Réunion")).toBe("reunion");
    expect(regionSlug("Hawke's Bay")).toBe("hawke-s-bay");
  });

  it("routes /regions and /region/{slug} both ways", () => {
    expect(parseRoute("/regions")).toEqual({ page: "regions" });
    expect(parseRoute("/region/rio-de-janeiro")).toEqual({ page: "region", slug: "rio-de-janeiro" });
    expect(pathFor({ page: "region", slug: "lithuania" })).toBe("/region/lithuania");
    expect(pathFor({ page: "regions" })).toBe("/regions");
  });
});
