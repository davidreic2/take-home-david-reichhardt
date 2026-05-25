"""End-to-end pipeline: extract -> transform -> load_sheets.

Each step is run as its own subprocess so that a failure in one step is
isolated and easy to spot in the logs. The next step only runs if the
previous one succeeded.

Usage:
  python -m src.orchestrate --start-date 2020-11-01 --end-date 2021-01-31
"""

import argparse
import subprocess
import sys


def run_step(name, args):
    cmd = [sys.executable, "-m", f"src.{name}"] + args
    print(f"\n{'=' * 60}\nSTEP: {name}\n{'=' * 60}")
    result = subprocess.run(cmd)
    if result.returncode != 0:
        sys.exit(f"\nFAILED at step '{name}' (exit code {result.returncode})")


def main():
    parser = argparse.ArgumentParser(description="Run the full pipeline end-to-end")
    parser.add_argument("--start-date", required=True, help="YYYY-MM-DD")
    parser.add_argument("--end-date", required=True, help="YYYY-MM-DD")
    args = parser.parse_args()

    run_step("extract", ["--start-date", args.start_date, "--end-date", args.end_date])
    run_step("transform", [])
    run_step("load_sheets", [])

    print("\nPipeline complete.")


if __name__ == "__main__":
    main()
