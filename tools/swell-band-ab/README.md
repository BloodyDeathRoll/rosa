# swell-band-ab - the partition check, A/B'd at the buoys

Does scaling GFS-Wave's long partitions toward ECMWF's period bands
(`spectral.reconcile_partitions`) bring the surf's input nearer the measured sea? NDBC
publishes the measured spectrum, so the height of the 10-12 s, 12-14 s ... waves is known
at every spectral buoy. No Open-Meteo quota: both models come from their public archives.

```sh
P=pipeline/.venv/bin/python
$P tools/swell-band-ab/ab_bands.py fetch data/verify/swell-band-ab 2026-10-24 2026-12-06
$P tools/swell-band-ab/ab_bands.py score data/verify/swell-band-ab
$P tools/swell-band-ab/ab_bands.py footprint 2026-12-07T00
```

`fetch` is resumable (about 6 s per valid time). NDBC keeps about 45 days of spectra, so
the window cannot start earlier than that. `score` prints bias / MAE / RMSE per band for
what ships, ECMWF's own bands and each candidate weight, over all hours and over the hours
where one model holds twice the other. `footprint` samples every spot for one valid time
and prints how far each candidate would move its biggest partition.

First used for `docs/CALIBRATION.md` 2026-12-07 (later entry), OPEN-ITEMS 47f.
