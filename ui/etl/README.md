# ui/etl - local pipeline engine

Mirrors the Azure pipeline stage by stage so it can be demonstrated and tested without Azure.

| File | Stage | Responsibility |
|---|---|---|
| `generator.py` | Extract | Same behaviour as `simulator/producer.py` (Poisson rate, bursts, duplicates, out-of-order, late, malformed) on a simulated clock, plus local-only fraud spikes and fast and slow card-testing attacks |
| `ingest.py` | Ingest | Partition assignment by `card_id` (CRC32 stand-in for the Event Hubs hash), throughput and arrival-lag summaries |
| `transform.py` | Transform | ASA time policy (late-arrival / out-of-order "Adjust"), watermark, query steps 0-3 (step 0 removes re-sent payments) |
| `alerts.py` | Transform | Query steps 4 and 7 (sliding velocity over 5 and 10 minutes) and step 5 (amount against its category average) |
| `enrich.py` | Transform | Query step 6 (reference join with card metadata, `credit_flag`) |
| `warehouse.py` | Load | Runs steps 0-7 and lands outputs in the three Cosmos DB containers; search and paging |
| `analytics.py` | Analyse | Datasets for the Power BI pages and the card drill-through |
| `threshold.py` | Transform | Velocity-threshold sweep (noise vs card-testing attack detection) for the Threshold explorer |
| `session.py` | - | Holds events, runs the background clock, saves every tick to SQLite |
| `result_cache.py` | - | Caches the pipeline result; reuses a recent one while the clock runs |
| `timeutil.py` | - | Shared time parsing and flooring helpers |

All stage functions are pure by convention (no printing, no input); `session.py` owns the state.