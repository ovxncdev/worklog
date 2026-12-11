# Measured results

Files in this directory are written by the benchmarks. They are never
edited by hand, and none are shipped with the code: a file is here only if
someone ran the benchmark on their machine.

| File | Written by | Method |
| --- | --- | --- |
| `forecast-performance.md`, `.json` | `benchmarks.forecast_performance` | [../forecast-performance.md](../forecast-performance.md) |
| `forecast-accuracy.md`, `.json` | `benchmarks.forecast_accuracy` | [../forecast-accuracy.md](../forecast-accuracy.md) |

```powershell
docker compose --env-file .env.test -f compose.bench.yaml run --rm --build bench
docker compose --env-file .env.test -f compose.bench.yaml run --rm accuracy
docker compose --env-file .env.test -f compose.bench.yaml down --volumes
```

Each run replaces the previous files. Commit them to record the result.
