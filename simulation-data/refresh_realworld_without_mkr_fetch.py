#!/usr/bin/env python3
"""Refresh all realworld files except MKR-holder API pull.

Use this for iterative reruns after the heavy MKR holder snapshot
has already been collected once.
"""

from refresh_realworld_data import run_refresh


def main() -> None:
    run_refresh(fetch_mkr_holders=False)


if __name__ == "__main__":
    main()

