"""Command line: run the scenarios and print the accuracy table.

uv run python -m dawri_sim                      (all scenarios, 30 days, seed 2026)
uv run python -m dawri_sim --scenario drift --days 60 --json results.json
"""

import argparse
import json
from pathlib import Path

from dawri_sim.report import run_scenario, to_json, to_markdown
from dawri_sim.scenarios import SCENARIOS


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="dawri_sim", description=__doc__)
    parser.add_argument("--scenario", choices=[*SCENARIOS, "all"], default="all")
    parser.add_argument("--days", type=int, default=30, help="simulated days (default 30)")
    parser.add_argument("--seed", type=int, default=2026, help="random seed (default 2026)")
    parser.add_argument(
        "--repeats", type=int, default=10, help="extra runs with seeds seed..seed+N-1 (default 10)"
    )
    parser.add_argument("--json", type=Path, help="also write the results to this JSON file")
    args = parser.parse_args(argv)

    names = list(SCENARIOS) if args.scenario == "all" else [args.scenario]
    results = [run_scenario(SCENARIOS[n], args.days, args.seed, args.repeats) for n in names]
    print(f"Dawri ETA simulator: {args.days} days, seed {args.seed}\n")
    print(to_markdown(results))
    if args.json:
        args.json.write_text(json.dumps(to_json(results), indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
