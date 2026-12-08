"""Stage 3b - spectral-lite pure functions (missed-swell guard, consistency proxy,
parametric spread) and their wiring through extract (join + agreement) and publish."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from rosa_pipeline.extract import extract_hours
from rosa_pipeline.fetch import RawForecast
from rosa_pipeline.models import SpectralSea, Spot, SwellPartition
from rosa_pipeline.publish import build_payload
from rosa_pipeline.score import score_hour
from rosa_pipeline.spectral import (
    BAND_RATIO_MAX,
    band_shares,
    consistency_score,
    implied_band_energy,
    missed_swells,
    parametric_spread_deg,
    reconcile_partitions,
)

T0 = datetime(2026, 7, 22, 0, 0, tzinfo=UTC)


def _sea(**kw) -> SpectralSea:
    return SpectralSea(time=T0, **kw)


def _swell(h: float, t: float, d: float = 270.0, kind: str = "swell", peak=None):
    return SwellPartition(height_m=h, period_s=t, direction_deg=d, kind=kind, peak_period_s=peak)


# --- missed-swell guard ---


def test_missed_swell_surfaces_unaccounted_band() -> None:
    sea = _sea(bands=(("h1417", 0.8),))
    (m,) = missed_swells(sea, partitions=())
    assert (m.period_lo_s, m.period_hi_s) == (14.0, 17.0)
    assert abs(m.height_m - 0.8) < 1e-9


def test_missed_swell_suppressed_by_matching_partition() -> None:
    # partition peak 15 s accounts for the 14-17 s band
    sea = _sea(bands=(("h1417", 0.8),))
    assert missed_swells(sea, (_swell(0.8, 11.0, peak=15.0),)) == []


def test_missed_swell_pad_credits_boundary_partition() -> None:
    # a 13.5 s partition sits within the 1 s pad of the 14-17 s band edge
    sea = _sea(bands=(("h1417", 0.8),))
    assert missed_swells(sea, (_swell(0.8, 13.5),)) == []


def test_missed_swell_residual_is_rms() -> None:
    # band 1.0 m, partition 0.6 m in-band → residual sqrt(1 - 0.36) = 0.8
    sea = _sea(bands=(("h1721", 1.0),))
    (m,) = missed_swells(sea, (_swell(0.6, 18.0),))
    assert abs(m.height_m - 0.8) < 0.01


def test_missed_swell_ignores_noise_bands() -> None:
    # below MISSED_MIN_HS_M - spectral noise, not a missed swell
    sea = _sea(bands=(("h2530", 0.2),))
    assert missed_swells(sea, ()) == []


# --- consistency proxy ---


def test_consistency_narrow_swell_scores_high() -> None:
    # old clean groundswell: the three periods converge
    assert consistency_score(_sea(pp1d=14.5, mwp=13.3, mp2=13.0)) == 100


def test_consistency_broad_windsea_scores_low() -> None:
    # wide windsea: Tp/Tm02 = 1.5, Tm-1,0/Tm02 = 1.17
    assert consistency_score(_sea(pp1d=9.0, mwp=7.0, mp2=6.0)) == 0


def test_consistency_mid_spectrum_scores_between() -> None:
    score = consistency_score(_sea(pp1d=12.0, mwp=9.7, mp2=9.0))
    assert score is not None and 20 < score < 80


def test_consistency_none_without_all_periods() -> None:
    assert consistency_score(_sea(pp1d=12.0, mwp=9.7)) is None


# --- parametric spread ---


def test_parametric_spread_by_class() -> None:
    assert parametric_spread_deg(_swell(1.0, 5.0, kind="wind")) == 35.0
    assert parametric_spread_deg(_swell(1.0, 8.0)) == 25.0
    assert parametric_spread_deg(_swell(1.0, 12.0)) == 20.0
    assert parametric_spread_deg(_swell(1.0, 12.0, peak=16.0)) == 24.0  # peak wins


# --- extract join + agreement ---


def _raw(n_hours: int = 2) -> RawForecast:
    times = [(T0 + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(n_hours)]
    marine = {
        "hourly": {
            "time": times,
            "wave_height": [1.0] * n_hours,
            "wave_direction": [270.0] * n_hours,
            "wave_period": [8.0] * n_hours,
            "wind_wave_height": [None] * n_hours,
            "wind_wave_direction": [None] * n_hours,
            "wind_wave_period": [None] * n_hours,
            "swell_wave_height": [1.0] * n_hours,
            "swell_wave_direction": [270.0] * n_hours,
            "swell_wave_period": [8.0] * n_hours,
            "secondary_swell_wave_height": [None] * n_hours,
            "secondary_swell_wave_direction": [None] * n_hours,
            "secondary_swell_wave_period": [None] * n_hours,
            "tertiary_swell_wave_height": [None] * n_hours,
            "tertiary_swell_wave_direction": [None] * n_hours,
            "tertiary_swell_wave_period": [None] * n_hours,
            "sea_surface_temperature": [25.0] * n_hours,
        }
    }
    weather = {
        "hourly": {
            "time": times,
            "wind_speed_10m": [10.0] * n_hours,
            "wind_direction_10m": [90.0] * n_hours,
            "wind_gusts_10m": [12.0] * n_hours,
        }
    }
    ensemble = {
        "hourly": {
            "time": times,
            "wave_height_ewam": [1.0] * n_hours,
            "wave_height_gwam": [1.0] * n_hours,
        }
    }
    return RawForecast(
        fetched_at="2026-07-22T00:00:00+00:00", marine=marine, weather=weather, ensemble=ensemble
    )


def test_extract_joins_nearest_spectral_within_tolerance() -> None:
    spectral = [_sea(swh=1.0, mwp=7.0)]
    h0, h1 = extract_hours(_raw(2), spectral=spectral)
    assert h0.spectral is spectral[0]  # exact hour
    assert h1.spectral is spectral[0]  # 1 h gap - within the 3 h join tolerance


def test_extract_leaves_spectral_none_beyond_tolerance() -> None:
    far = [SpectralSea(time=T0 + timedelta(hours=12), swh=1.0)]
    h0, _h1 = extract_hours(_raw(2), spectral=far)
    assert h0.spectral is None


def test_ecmwf_swh_joins_agreement_pool() -> None:
    without = extract_hours(_raw(1))[0]
    assert without.n_models == 2
    # a third, agreeing member tightens nothing but must be counted
    with_member = extract_hours(_raw(1), spectral=[_sea(swh=1.0)])[0]
    assert with_member.n_models == 3
    assert with_member.agreement_score == 1.0
    # a wildly disagreeing ECMWF pulls agreement down
    disagree = extract_hours(_raw(1), spectral=[_sea(swh=3.0)])[0]
    assert disagree.agreement_score is not None
    assert disagree.agreement_score < with_member.agreement_score


def test_ecmwf_member_is_compared_at_the_hour_not_the_nearest_step() -> None:
    # every model forecasts the SAME arrival, 1.0 -> 2.5 m over 6 h; ECMWF on its native
    # 6-hourly steps. A time offset is not model disagreement (CALIBRATION.md 2026-09-19).
    raw = _raw(7)
    ramp = [1.0 + 0.25 * i for i in range(7)]
    raw.ensemble["hourly"]["wave_height_ewam"] = list(ramp)
    raw.ensemble["hourly"]["wave_height_gwam"] = list(ramp)
    steps = [
        SpectralSea(time=T0, swh=1.0, mwd=270.0),
        SpectralSea(time=T0 + timedelta(hours=6), swh=2.5, mwd=270.0),
    ]
    hours = extract_hours(raw, spectral=steps)
    assert [h.agreement_score for h in hours] == [1.0] * 7
    assert hours[2].spectral is steps[0]  # the shape join is still the nearest step


# --- publish rendering ---

SPOT = Spot(
    id="test-spot",
    name="Test Spot",
    lat=32.2,
    lon=34.55,
    timezone="Asia/Jerusalem",
    offshore_point=(32.2, 34.55),
    offshore_direction=90.0,
    shore_normal=270.0,
    swell_window=(250.0, 320.0),
    height_coeff=1.0,
    break_type="beach",
    ideal_wind_dir=(60.0, 120.0),
    ideal_size_m=(0.8, 2.0),
)


def test_publish_renders_spectral_block_and_spread() -> None:
    spectral = [_sea(swh=1.0, mwd=280.0, mwp=13.3, pp1d=14.5, mp2=13.0, bands=(("h1417", 0.8),))]
    hours = extract_hours(_raw(2), spectral=spectral)
    scored = [score_hour(SPOT, h, None) for h in hours]
    payload = build_payload(SPOT, scored, fetched_at="2026-07-22T00:00:00+00:00", now=T0)

    hour = payload["hours"][0]
    assert hour["spectral"]["consistency"] == 100
    # the 8 s partition can't account for the 14-17 s band → missed swell surfaced
    (missed,) = hour["spectral"]["missed"]
    assert missed["t"] == [14.0, 17.0]
    assert missed["h"] == 0.8
    assert missed["energy_kw"] > 0
    # every published partition carries its modeled spread
    assert all(s["spread"] > 0 for s in hour["swells"])
    assert payload["spectral_meta"]["member"] == "ecmwf-ifs-0p25 (open data)"
    assert payload["spectral_meta"]["spread"] == "parametric (modeled)"
    assert "ECMWF" in payload["attribution"]


def test_publish_omits_spectral_when_member_absent() -> None:
    hours = extract_hours(_raw(2))
    scored = [score_hour(SPOT, h, None) for h in hours]
    payload = build_payload(SPOT, scored, fetched_at="2026-07-22T00:00:00+00:00", now=T0)
    assert "spectral" not in payload["hours"][0]
    assert payload["spectral_meta"]["member"] is None
    assert "ECMWF" not in payload["attribution"]


# --- the partition split checked against ECMWF's bands (2026-12-07, Lazy Left) ---

# GFS-Wave and ECMWF at Lazy Left's sea point, 2026-12-07 morning: the same 1.0 m total,
# split as a 10.3 s swell by one and as short chop by the other
LAZY_LEFT = (
    _swell(0.75, 10.34, 154.0),
    _swell(0.63, 5.51, 74.0, kind="wind"),
    _swell(0.25, 8.36, 261.0),
)
LAZY_LEFT_SEA = _sea(
    swh=1.0,
    bands=(
        ("h1012", 0.24),
        ("h1214", 0.20),
        ("h1417", 0.19),
        ("h1721", 0.15),
        ("h2125", 0.05),
        ("h2530", 0.0),
    ),
)


def test_band_shares_put_a_swell_in_its_own_band_and_chop_in_none() -> None:
    ten = band_shares(10.3)
    assert ten[0] == max(ten) and 0.3 < ten[0] < 0.45
    assert sum(ten) < 1.0  # the rest is shorter than 10 s, where ECMWF has no band
    sixteen = band_shares(16.0)
    assert sixteen[2] == max(sixteen) and sum(sixteen) > 0.85
    assert sum(band_shares(5.5)) < 1e-3


def test_reconcile_ships_at_full_weight_both_ways() -> None:
    # the owner's call from the buoy A/B (2026-12-07) and the satellite year (2026-12-08)
    assert reconcile_partitions(LAZY_LEFT, LAZY_LEFT_SEA) == reconcile_partitions(
        LAZY_LEFT, LAZY_LEFT_SEA, 1.0, False
    )
    assert reconcile_partitions(LAZY_LEFT, LAZY_LEFT_SEA, 0.0, True) is LAZY_LEFT


def test_reconcile_lowers_the_swell_ecmwf_does_not_hold() -> None:
    swell, chop, short = reconcile_partitions(LAZY_LEFT, LAZY_LEFT_SEA, 1.0, True)
    assert 0.4 < swell.height_m < 0.55  # was 0.75
    assert (swell.period_s, swell.direction_deg) == (10.34, 154.0)
    # ECMWF's bands start at 10 s: it has no word on a 5.5 s sea or an 8.4 s swell
    assert chop is LAZY_LEFT[1] and short is LAZY_LEFT[2]
    half = reconcile_partitions(LAZY_LEFT, LAZY_LEFT_SEA, 0.5, True)[0]
    assert swell.height_m < half.height_m < 0.75


def test_reconcile_down_only_never_raises_and_both_ways_is_capped() -> None:
    parts = (_swell(0.3, 15.0),)
    big = _sea(bands=tuple((name, 2.0) for name in ("h1012", "h1214", "h1417", "h1721")))
    assert reconcile_partitions(parts, big, 1.0, True) == parts
    (raised,) = reconcile_partitions(parts, big, 1.0, False)
    assert 0.3 < raised.height_m <= 0.3 * BAND_RATIO_MAX**0.5 + 1e-9


def test_reconcile_agreeing_models_change_nothing() -> None:
    parts = (_swell(1.2, 14.0),)
    same = _sea(
        bands=tuple(
            zip(
                ("h1012", "h1214", "h1417", "h1721", "h2125", "h2530"),
                (e**0.5 for e in implied_band_energy(parts)),
                strict=True,
            )
        )
    )
    (out,) = reconcile_partitions(parts, same, 1.0, False)
    assert abs(out.height_m - 1.2) < 1e-3


def test_reconcile_needs_ecmwf() -> None:
    assert reconcile_partitions(LAZY_LEFT, None, 1.0, True) is LAZY_LEFT
    assert reconcile_partitions(LAZY_LEFT, _sea(swh=1.0), 1.0, True) is LAZY_LEFT
