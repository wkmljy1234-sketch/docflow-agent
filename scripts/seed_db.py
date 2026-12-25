#!/usr/bin/env python3
from __future__ import annotations

import argparse
import os

from docflow_agent.config import get_settings
from docflow_agent.db import Database
from docflow_agent.policy import seed_database


def main() -> None:
    parser = argparse.ArgumentParser(description="Initialize PostgreSQL, pgvector, purchase orders, and policy embeddings.")
    parser.add_argument("--reset", action="store_true", help="Remove existing demo workflows and events before seeding.")
    args = parser.parse_args()
    settings = get_settings()
    db = Database(settings.database_url)
    counts = seed_database(db, settings, reset=args.reset)
    print(f"database ready: {counts}")


if __name__ == "__main__":
    main()
