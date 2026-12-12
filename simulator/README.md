# Dawri queue simulator

Generates realistic days at a branch (customer arrivals, service times, no-shows) and measures
how far Dawri's waiting-time estimate is from the real wait. It compares two models that use
the same formula, people ahead x minutes per customer / open counters:

- **naive**: the fixed minutes per customer the admin typed in (Dawri up to v0.7.0)
- **smart**: those minutes blended with the latest real service times (Dawri from v0.8.0)

The smart model is imported from `backend/app/services/eta.py`, so the simulator measures the
code that ships.

## Run

```powershell
cd simulator
uv sync
uv run python -m dawri_sim
```

Options: `--scenario wrong-defaults|right-defaults|drift|all`, `--days 30`, `--seed 2026`,
`--repeats 10` (extra runs with the next seeds, to show how much the result depends on luck)
and `--json results.json`. The same seed always gives the same numbers.

## Model

- One line per service, first come first served, with its own counters (an M/G/c queue).
- Arrivals: a Poisson process whose rate changes every hour (morning rush, quiet lunch,
  afternoon peak). Joining closes at 16:00; the line is then served out.
- Service times: log-normal with the scenario's real average and a coefficient of variation of
  0.6. 5% of called customers do not come; the counter waits 2 minutes, then calls the next.
- At the moment a customer joins, both models predict the wait; the actual wait is the time
  until they are called. The smart model only sees services that had finished by then.

## Scenarios

| Name | What it tests |
|---|---|
| `wrong-defaults` | The admin's defaults differ from the real averages (A 5 vs 7, B 8 vs 6, C 12 vs 15 min) |
| `right-defaults` | Control: the defaults are exactly right, so learning cannot help |
| `drift` | Defaults start right, then service A slows from 6 to 9 minutes on day 10 |

The measured results and how to read them are in [docs/EVALUATION.md](../docs/EVALUATION.md).

## Checks

```powershell
uv run ruff check .
uv run mypy
uv run pytest
```
