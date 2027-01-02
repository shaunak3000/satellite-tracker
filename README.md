# Satellite Overhead Tracker

**Live app: [shaunak3000.github.io/satellite-tracker](https://shaunak3000.github.io/satellite-tracker/)**

[![The app's opening view: a live globe with every active satellite, type switches and the next passes](docs/globe.png)](https://shaunak3000.github.io/satellite-tracker/)

A single-page web app that shows every satellite above your horizon right now — computed entirely in your browser from live orbital data. No backend, no API keys: the page loads a daily-refreshed catalog of ~17,000 active satellites and propagates each orbit locally with SGP4.

## What's in the app

### Views

- **Globe** — an interactive Three.js globe (real NASA Blue Marble texture) that fills the opening screen with every active satellite. Choose "See your own sky" to stand at your location and look around at only the satellites above your horizon; click any dot to select it. A button hides the globe, and your choice is remembered.
- **Next over you** — the next four passes of the International Space Station, Tiangong and Hubble over your location.
- **Your sky as a map** — a polar plot of the sky: center is straight up, the edge is the horizon, north at top.
- **How high they fly** — altitude against distance along the ground, on a log scale so low and geostationary orbits both show.
- **Table** — every overhead satellite with name, catalog number, height in the sky, direction, altitude, and ground distance, sortable by any column.

![Ground-level view facing south, with the horizon, compass and geostationary arc](docs/sky.png)

![Sky map and altitude chart](docs/overview.png)

### Selection & detail drawer

Click any satellite (table row, pass, or any dot) to open a detail drawer with:

- Live position: elevation, azimuth, altitude, ground distance, and range, updating in place.
- **Next-pass prediction** — when the satellite will next rise above 10°, where to look (compass direction), how high it will get, and how long it stays visible. Computed by stepping the orbit up to 36 hours ahead.
- **About** — status, country, launch date and site, perigee–apogee altitude, orbit period, and inclination, from the CelesTrak satellite catalog.

![Detail drawer — live position, metadata, and next-pass prediction for a selected satellite](docs/drawer.png)

### Controls

- **Search** — find any satellite by name or NORAD ID, overhead or not.
- **Use my location** — browser geolocation, with St Paul, MN as the silent default.
- **Minimum height slider** — hide satellites low on the horizon.
- **Type switches** — Space station (ISS), Starlink, Navigation, Weather, Military, Everything else; they filter the globe, charts and table together. (Starlink is ~two-thirds of everything up there, so it gets its own toggle.)
- Positions recompute every 30 seconds; the catalog itself is cached in your browser for 24 hours.

## How it works

| Piece | Role |
| --- | --- |
| `index.html` | The entire app — UI, orbit propagation, and all three visualizations in one file |
| `assets/fonts/` | The Geist typeface, self-hosted under the SIL Open Font License |
| `fetch_tles.py` | Fetches TLEs for all active satellites from [CelesTrak](https://celestrak.org/) and enriches them with SATCAT metadata (country, launch, orbit) in one pass |
| `tles.json` | The resulting catalog, committed daily by CI |
| `.github/workflows/fetch_tles.yml` | GitHub Action that runs the fetch every day at 06:00 UTC |
| `analysis/` | Orbit-analytics notebooks: coverage simulation and orbit decay (see below) |

Orbit propagation uses [satellite.js](https://github.com/shashwatak/satellite-js) (SGP4) against each satellite's two-line element set. Charts are [Chart.js](https://www.chartjs.org/); the globe is [Three.js](https://threejs.org/), loaded separately, and skipped if you hide the globe. Satellites are identified by NORAD catalog number throughout (names collide; catalog numbers don't). Debris and spent rocket bodies are filtered out at both fetch time and load time.

Because TLE accuracy decays from its epoch, the catalog is refreshed once a day — matching how often the upstream data meaningfully changes — and the page serves stale-but-fine data from cache between refreshes.

## Orbit analytics

Beyond the live view, [`analysis/coverage.ipynb`](analysis/coverage.ipynb) asks the statistical
version of the tracker's question: **how many satellites are overhead at any instant, and how
does that depend on where you live?** It propagates all ~15,900 orbits with SGP4 for a simulated
day at 60-second resolution, with observers placed every 5° of latitude.

![Mean satellites above 10° elevation vs observer latitude, by category](docs/overhead_by_latitude.png)

A few of the findings:

- **"Other" beats Starlink at every latitude** despite Starlink being 67% of the catalog —
  high-altitude satellites linger above the horizon for hours while a 550 km Starlink crosses
  the sky in minutes. Population and presence are different things.
- **Starlink coverage peaks near 50–55°N**, the density edge of its 53°-inclination shells,
  then collapses toward the poles.
- **Navigation is engineered flat**: the GNSS constellations hold a near-constant ~40
  satellites above 10° from equator to pole — flatness is the design spec.
- **Geostationary satellites have zero passes** — always up, until Earth's curvature hides
  them entirely past ~75°N. (The notebook's GEO pick is position-aware: it discovered that
  GOES 14, the in-orbit spare, has drifted to ~131°E and never rises over Minnesota.)

The coverage notebook also maps the whole population by altitude and inclination — every cluster is a
different engineering answer to "where do you want to be over Earth?":

![Active satellites by mean altitude and inclination](docs/population_map.png)

### How fast do orbits fall?

The daily catalog commits double as a time series, so [`analysis/decay.ipynb`](analysis/decay.ipynb)
reads this repo's own git history to track how orbits have changed since March 2026.

![ISS mean altitude over time, with reboosts marked](docs/iss_reboosts.png)

- **The ISS loses about 40 m a day** and gets pushed back up every month or three.
- **Altitude matters enormously:** typical daily loss drops about tenfold between 375 km and 475 km.
- **Starlink is moving down:** over a quarter of tracked Starlinks flew above 500 km in March 2026,
  and almost none did by the end of December.

![Altitude lost per day against altitude](docs/drag_by_altitude.png)

![Starlink altitude distribution by week](docs/starlink_altitudes.png)

## Running locally

It's a static page: clone the repo and open `index.html`, or serve the folder with any static server:

```sh
python -m http.server
# → http://localhost:8000
```

Committing to `main` is the deploy — GitHub Pages serves the repo root directly.
