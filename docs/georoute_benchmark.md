# GeoRoute Benchmark: Blind vs First-Available vs Nearest

- Seed: `20261219` | Days: `5` | Tractors: `8` | Bookings: `200`
- Graph: static 7 Indore villages + 1 depot (`data/geo_static.json`)
- Every plan is replayed with **real** Dijkstra travel times after scheduling.

| Metric | (A) Travel-Blind | (B) GeoRoute (first) | (C) GeoRoute (nearest) |
|--------|-----------------:|---------------------:|-----------------------:|
| Jobs scheduled | 200 | 183 | 184 |
| Jobs completed / day | 40.0 | 36.6 | 36.8 |
| Late arrivals | 175 | 0 | 0 |
| Total delay (min) | 61737.0 | 0.0 | 0.0 |
| Total travel (min) | 23479.8 | 12764.6 | 6395.3 |
| Total idle (min) | 4530.4 | 2655.4 | 9929.7 |
| Promise-keeping rate (%) | 12.5 | 100.0 | 100.0 |

> Honest note: travel-blind scheduling packs more jobs on paper, because it assumes zero
> transit time between villages — resulting in severe late arrivals and cascading delays on replay.
