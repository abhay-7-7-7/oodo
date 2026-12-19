# FairQueue Season Benchmark (FIFO vs FairQueue)

- Seed: `20261219`
- Farmers: `1200` (70% small farmers <= 5 acres)
- Bookings: `600` over `20` days (front-loaded surge)
- Capacity: `8` tractors (`24` jobs/day)

| Metric | FIFO | FairQueue | Notes |
|--------|------|-----------|-------|
| Mean wait (h) | 169.07 | 169.07 | Lower is better |
| P95 wait (h) | 286.03 | 286.03 | Lower is better |
| Deadline-miss rate (%) | 62.17 | 57.33 | Lower is better |
| Jain fairness index (wait) | 0.8043 | 0.7931 | Higher is better (max 1.0) |
| Small-farmer mean wait (h) | 167.58 | 167.47 | <= 5 acres; lower is better |
| Utilisation (%) | 100.0 | 100.0 | Higher is better |

> Honest note: both policies serve the exact same booking stream under identical capacity,
> so trade-offs between deadline misses, tail wait (p95), and fairness appear directly above.
