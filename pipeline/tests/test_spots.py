from pathlib import Path

import pytest

from rosa_pipeline.spots import load_spots, load_spots_file
from rosa_pipeline.transform import in_window

SPOTS_DIR = Path(__file__).resolve().parents[2] / "data" / "spots"


def test_loads_israel_seed():
    spots = load_spots_file(SPOTS_DIR / "israel.yaml")
    assert len(spots) == 47


def test_beit_yanai_fields():
    spots = load_spots(SPOTS_DIR)
    by = spots["beit-yanai"]
    assert by.name == "Beit Yanai"
    # offshore_direction derived from the local coast tangent (W-facing coast → ~90-120)
    assert 90 <= by.offshore_direction <= 120
    # geometry-derived 2026-08-02 (`rosa-pipeline horizon`), replacing the [250,340] regional
    # default. A window must always contain the shore normal it belongs to - that invariant is
    # the point, the exact arc is data and will move again when a pin or a scan does.
    assert by.swell_window == (210, 5)
    assert in_window(by.shore_normal, by.swell_window)
    assert by.height_coeff == 1.0
    # sampled at its own coord pushed ~0.06° west, not a shared regional point
    assert by.offshore_point == (32.3817, 34.8035)
    assert by.timezone == "Asia/Jerusalem"
    assert by.ideal_size_m == (0.6, 1.5)


def test_per_spot_override_survives_merge():
    """An inline swell_window must beat the region anchor's. Asserted against the anchor
    rather than a literal, so a re-derived window cannot quietly turn this into a no-op."""
    spots = load_spots(SPOTS_DIR)
    israel_default = (250, 340)
    assert spots["bat-galim"].swell_window != israel_default
    assert spots["bat-galim"].swell_window == (255, 65)  # north-facing Haifa bay


def test_shore_normal_defaults_to_opposite_offshore_wind():
    spots = load_spots(SPOTS_DIR)
    by = spots["beit-yanai"]  # no explicit shore_normal → derived
    assert by.shore_normal == (by.offshore_direction + 180) % 360


def test_shore_normal_override_decouples_from_wind():
    # Arugam Bay: best wind is the SW monsoon (offshore_direction ~245) but the coast faces
    # E/SE - shore_normal is set explicitly and must NOT be offshore_direction + 180.
    spots = load_spots(SPOTS_DIR)
    ab = spots["arugam-bay"]
    assert ab.offshore_direction == 245
    assert ab.shore_normal == 115


def test_per_spot_points_are_distinct():
    # neighbours no longer collapse onto one shared sample point (the identical-forecast bug)
    spots = load_spots(SPOTS_DIR)
    assert spots["hilton"].offshore_point != spots["kontiki"].offshore_point


def test_derived_directions_vary():
    spots = load_spots(SPOTS_DIR)
    dirs = {round(s.offshore_direction) for s in spots.values()}
    assert len(dirs) > 5  # not all pinned to a single default angle


def test_committed_bathy_profiles_match_their_spots():
    """Every committed profile belongs to a live spot AND was cast from where that spot
    sits now. Catches the two ways bathymetry rots: a removed spot leaving an orphan
    file, and a moved pin leaving depths sampled somewhere else."""
    from rosa_pipeline.bathymetry import load_profile

    bathy_dir = SPOTS_DIR / "derived" / "bathy"
    spots = load_spots(SPOTS_DIR)
    # the captured elevations map shares the directory but is not a profile
    ids = sorted(p.stem for p in bathy_dir.glob("*.json") if p.stem != "bathy_elevations")

    orphans = [i for i in ids if i not in spots]
    assert orphans == [], f"profiles with no spot: {orphans}"

    stale = [i for i in ids if not load_profile(i, bathy_dir).matches_spot(spots[i])]
    assert stale == [], f"profiles cast from superseded coordinates - re-cut them: {stale}"


def test_committed_tide_constants_match_their_spots():
    """Every committed constant set belongs to a live spot AND was sampled at the
    offshore point that spot casts now. The bathy profile has had this guard since
    2026-07; tide never did, and on 2026-08-27 a `tide --all` re-run silently rewrote
    18 California/Oregon/Washington spots whose origin came from a superseded pin -
    `bandon` was predicting the tide 12 km from where the spot sits. Re-run
    `tide --spot <id>` (needs the local EOT20 grids) to fix a failure here."""
    from rosa_pipeline.tide import load_constants

    tide_dir = SPOTS_DIR / "derived" / "tide"
    spots = load_spots(SPOTS_DIR)
    ids = sorted(p.stem for p in tide_dir.glob("*.json"))

    orphans = [i for i in ids if i not in spots]
    assert orphans == [], f"tide constants with no spot: {orphans}"

    stale = [i for i in ids if not load_constants(tide_dir, i).matches_spot(spots[i])]
    assert stale == [], f"tide constants sampled at superseded points - re-cut them: {stale}"


def test_seaward_directions_agree_with_each_other():
    """``shore_normal`` aims the seabed ray the wave physics marches along, while
    ``offshore_bearing`` aims the forecast sample point. Both mean "out to sea", so
    they cannot disagree by much - when they did, the ray ran up the beach and the
    spot forecast collapsed to nothing (Fishermen Bay was 102 deg out, six of nine
    depth samples on dry land, 69% of its hours reading 0.0-0.1 m; 2026-07-29)."""
    import yaml

    from rosa_pipeline.transform import angle_diff

    bad = []
    # loaded ONCE: this used to re-read and re-derive the whole DB per hand-set bearing,
    # which is 109 full loads today and grows with the fleet (40.7 s of the suite at 1383
    # spots, against 0.4 s for every sibling test that loads it once).
    spots = load_spots(SPOTS_DIR)
    for path in sorted(SPOTS_DIR.glob("*.yaml")):
        for entry in (yaml.safe_load(path.read_text()) or {}).get("spots", []):
            bearing = entry.get("offshore_bearing")
            if bearing is None:
                continue  # no hand-set sample ray: the derived normal is all there is
            spot = spots[entry["id"]]
            off = angle_diff(float(bearing), spot.shore_normal)
            if off > 45:
                bad.append(f"{entry['id']} ({off:.0f} deg)")
    assert bad == [], (
        "these spots aim their depth profile and their sample point at different "
        f"seas - set shore_normal and re-cut the profile: {bad}"
    )


def test_committed_profiles_reach_open_water():
    """A profile whose seaward end is dry land is pointing the wrong way: the physics
    would march the swell up a hillside and break it to nothing."""
    from rosa_pipeline.bathymetry import load_profile

    bathy_dir = SPOTS_DIR / "derived" / "bathy"
    spots = load_spots(SPOTS_DIR)
    dry = []
    for sid in sorted(spots):
        profile = load_profile(sid, bathy_dir)
        if profile is not None and profile.offshore_depth_m <= 0:
            dry.append(f"{sid} ({profile.offshore_depth_m:.0f} m)")
    assert dry == [], f"profiles whose deep end is above water: {dry}"


def test_offshore_wind_comes_from_the_land():
    """``offshore_direction`` is where an OFFSHORE wind blows from, so it has to sit on
    the landward side of the beach - within 90 deg of ``shore_normal`` + 180. Past that
    the spot calls an onshore wind offshore and rates blown-out days as clean (Fishermen
    Bay was 102 deg out, calling the SW monsoon offshore; 2026-07-29)."""
    from rosa_pipeline.transform import angle_diff

    spots = load_spots(SPOTS_DIR)
    backwards = [
        f"{sid} ({angle_diff(s.offshore_direction, (s.shore_normal + 180) % 360):.0f} deg)"
        for sid, s in sorted(spots.items())
        if angle_diff(s.offshore_direction, (s.shore_normal + 180) % 360) >= 90
    ]
    assert backwards == [], f"spots whose offshore wind blows in off the sea: {backwards}"


def test_every_spot_carries_a_town():
    """Search matches name, region, town and id (web/src/pages/SearchPage.tsx), and the town
    is the half users actually type: "Puerto Escondido" holds three breaks, none of them
    named that, and "tel aviv" holds several more. A spot without one is invisible to the
    search its own town would have found. Derived from the nearest OSM place node, so this
    is a data completeness check, not a judgement about which town is right."""
    spots = load_spots(SPOTS_DIR)
    missing = sorted(s.id for s in spots.values() if not (s.town or "").strip())
    assert missing == [], f"spots with no town: {missing[:10]}"


def test_every_region_file_declares_its_country():
    """The favourites chips group by country (Hokkaido and Okinawa under Japan, Hawaii and
    the Florida regions under USA): a region file without `country:` would fall back to its
    own region name and split a country's spots across two chips again (2026-10-09)."""
    import yaml

    missing = sorted(
        p.stem
        for p in SPOTS_DIR.glob("*.yaml")
        if not str(
            (yaml.safe_load(p.read_text(encoding="utf-8")) or {}).get("country") or ""
        ).strip()
    )
    assert missing == [], f"region files with no country: {missing}"


def test_every_cam_can_follow_its_stream():
    """A 24/7 stream gets a new video id on every restart, so the committed `yt` rots within
    hours; the player finds the current one as the newest same-title broadcast in the
    channel's feed (web/src/cams.ts). A cam without its channel id and title is back to
    rotting - the loader refuses one, and this pins that every committed cam got through."""
    spots = load_spots(SPOTS_DIR)
    cams = [(s.id, c) for s in spots.values() for c in s.cams]
    assert cams, "no cams loaded - the check below would pass vacuously"
    bad = [
        sid for sid, c in cams if not (c.channel_id.startswith("UC") and len(c.channel_id) == 24)
    ]
    assert bad == [], f"cams with no usable channel id: {bad}"
    assert [sid for sid, c in cams if not c.title.strip()] == []


def test_shore_type_is_optional_and_validated(tmp_path):
    """`shore` (swim mode's rock/reef banner) is unset by default and only ever one of four
    words. Nothing in the fleet sets it yet; the field is wired, not populated."""
    spots = load_spots(SPOTS_DIR)
    assert all(s.shore is None for s in spots.values())
    yaml_ok = """
spots:
  - id: reefy
    name: Reefy
    lat: 32.0
    lon: 34.7
    timezone: Asia/Jerusalem
    offshore_direction: 90
    swell_window: [250, 340]
    height_coeff: 1.0
    break_type: reef
    shore: reef
    ideal: {wind_dir: [45, 135], size_m: [0.6, 1.5]}
"""
    (tmp_path / "t.yaml").write_text(yaml_ok)
    (reefy,) = load_spots_file(tmp_path / "t.yaml")
    assert reefy.shore == "reef"
    (tmp_path / "bad.yaml").write_text(yaml_ok.replace("shore: reef", "shore: pebbles"))
    with pytest.raises(ValueError, match="shore must be"):
        load_spots_file(tmp_path / "bad.yaml")


def test_level_is_optional_ordered_and_named(tmp_path):
    """`level: [lowest, highest]` + `hazards:` feed the web's Surfer level card. Local
    knowledge only, so both are unset unless a spot file sets them."""
    yaml_ok = """
spots:
  - id: rippy
    name: Rippy
    lat: 32.0
    lon: 34.7
    timezone: Asia/Jerusalem
    offshore_direction: 90
    swell_window: [250, 340]
    height_coeff: 1.0
    break_type: beach
    level: [intermediate, expert]
    hazards: "Dangerous rip currents"
    ideal: {wind_dir: [45, 135], size_m: [0.6, 1.5]}
"""
    (tmp_path / "t.yaml").write_text(yaml_ok)
    (rippy,) = load_spots_file(tmp_path / "t.yaml")
    assert rippy.level == (1, 2)
    assert rippy.hazards == "Dangerous rip currents"
    for bad, match in [
        ("level: [expert, intermediate]", "lowest to highest"),
        ("level: [intermediate, legend]", "level must be"),
    ]:
        (tmp_path / "bad.yaml").write_text(yaml_ok.replace("level: [intermediate, expert]", bad))
        with pytest.raises(ValueError, match=match):
            load_spots_file(tmp_path / "bad.yaml")
    (tmp_path / "bad.yaml").write_text(yaml_ok.replace("    level: [intermediate, expert]\n", ""))
    with pytest.raises(ValueError, match="hazards needs a level"):
        load_spots_file(tmp_path / "bad.yaml")
