"""
Ingest excel data into an sqlite database.
Pipeline: Excel → Pydantic schema validation → SQLite.

Usage
-----
    python data/db_loader.py                              # defaults
    python data/db_loader.py --source data/raw/test_data.xlsx --db household.db
    python data/db_loader.py --source data/raw/test_data.xlsx --db household.db --reset

Options
-------
  --source   Path to the Excel file            [default: data/raw/test_data.xlsx]
  --db       Path for the SQLite database file [default: data/household.db]
  --reset    Drop and recreate the table before loading (idempotent re-run)
  --batch    Insert batch size                 [default: 500]
  --verbose  Print per-batch progress
"""

from __future__ import annotations

import argparse
import logging
import sqlite3
import sys
from pathlib import Path
from typing import Iterator

import pandas as pd
from pydantic import ValidationError

# Allow running from the project root without installing as a package
# for testing purposes
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from data.schema import (
  CREATE_INDEXES_SQL,
  CREATE_TABLE_SQL,
  INSERT_SQL,
  HouseholdRecord,
)

logging.basicConfig(
  level=logging.INFO,
  format="%(asctime)s  %(levelname)-8s  %(message)s",
  datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)


# helper functions

def _read_excel(path: Path) -> pd.DataFrame:
  """Load the 'Test Data' sheet and normalise column names."""
  log.info("Reading Excel file: %s", path)
  df = pd.read_excel(path, sheet_name="Test Data", engine="openpyxl")
  log.info("Loaded %d rows × %d columns", *df.shape)
  return df


def _iter_records(
    df: pd.DataFrame,
) -> Iterator[tuple[HouseholdRecord | None, dict, str | None]]:
  """
  Yield (validated_record | None, raw_row_dict, error_message | None).
  Rows that fail validation are yielded with None + the error text so the
  caller can decide whether to skip or abort.
  """
  for _, row in df.iterrows():
    raw = row.to_dict()

    # Pydantic needs str for created_at (openpyxl already gives str here)
    # and datetime for date (openpyxl gives datetime).  No extra massage needed.

    try:
      record = HouseholdRecord.model_validate(raw)
      yield record, raw, None
    except ValidationError as exc:
      yield None, raw, str(exc)


def _setup_db(conn: sqlite3.Connection, reset: bool) -> None:
  """Create the table and indexes; optionally drop first."""
  cur = conn.cursor()
  if reset:
    log.warning("--reset flag set: dropping existing table")
    cur.execute("DROP TABLE IF EXISTS household_predictions")
  cur.execute(CREATE_TABLE_SQL)
  for idx_sql in CREATE_INDEXES_SQL:
    cur.execute(idx_sql)
  conn.commit()
  log.info("Schema ready")


def _insert_batch(
  conn: sqlite3.Connection,
  batch: list[HouseholdRecord],
) -> int:
  """Insert a list of validated records; return number actually inserted."""
  tuples = [r.to_db_tuple() for r in batch]
  cur = conn.cursor()
  cur.executemany(INSERT_SQL, tuples)
  conn.commit()
  return cur.rowcount  # rows affected by last statement (approximation)


# Main ingestion function

def ingest(
  source: Path,
  db_path: Path,
  reset: bool = False,
  batch_size: int = 500,
  verbose: bool = False,
) -> dict:
  """
  Run the full ingestion pipeline.

  Returns a summary dict with keys:
      total_rows, inserted, skipped, validation_errors
  """
  df = _read_excel(source)

  db_path.parent.mkdir(parents=True, exist_ok=True)
  conn = sqlite3.connect(db_path)

  try:
    _setup_db(conn, reset)

    batch: list[HouseholdRecord] = []
    total = inserted = skipped = errors = 0

    for record, raw, err in _iter_records(df):
      total += 1

      if err:
        errors += 1
        skipped += 1
        log.warning(
          "Validation error on row id=%s household_id=%s — %s",
          raw.get("id"),
          raw.get("household_id"),
          err,
        )
        continue

      batch.append(record)

      if len(batch) >= batch_size:
        n = _insert_batch(conn, batch)
        inserted += len(batch)
        if verbose:
            log.info("Inserted batch (%d rows). Running total: %d", len(batch), inserted)
        batch.clear()

    # Flush remainder
    if batch:
      _insert_batch(conn, batch)
      inserted += len(batch)

    # Verify row count in DB
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM household_predictions")
    db_count = cur.fetchone()[0]

    summary = {
      "total_rows": total,
      "inserted": inserted,
      "skipped": skipped,
      "validation_errors": errors,
      "db_row_count": db_count,
    }
    return summary

  finally:
    conn.close()


# CLI entry point

def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Load household predictions Excel into SQLite")
    p.add_argument(
      "--source",
      type=Path,
      default=Path("./raw/test_data.xlsx"),
      help="Path to the Excel source file",
    )
    p.add_argument(
      "--db",
      type=Path,
      default=Path("data/household.db"),
      help="Path for the SQLite output database",
    )
    p.add_argument(
      "--reset",
      action="store_true",
      help="Drop and recreate the table (full reload)",
    )
    p.add_argument(
      "--batch",
      type=int,
      default=500,
      help="Insert batch size (default: 500)",
    )
    p.add_argument(
      "--verbose",
      action="store_true",
      help="Print per-batch progress",
    )
    return p.parse_args()


if __name__ == "__main__":
  args = _parse_args()

  log.info("Source : %s", args.source)
  log.info("DB     : %s", args.db)
  log.info("Reset  : %s", args.reset)

  summary = ingest(
    source=args.source,
    db_path=args.db,
    reset=args.reset,
    batch_size=args.batch,
    verbose=args.verbose,
  )

  log.info("─" * 50)
  log.info("Ingestion complete")
  log.info("  Total rows read     : %d", summary["total_rows"])
  log.info("  Rows inserted       : %d", summary["inserted"])
  log.info("  Rows skipped        : %d", summary["skipped"])
  log.info("  Validation errors   : %d", summary["validation_errors"])
  log.info("  Rows in DB          : %d", summary["db_row_count"])

  if summary["validation_errors"]:
    log.warning(
      "%d rows failed validation and were NOT loaded. "
      "Review logs above for details.",
      summary["validation_errors"],
    )
    sys.exit(1)

  sys.exit(0)
