"""Lightweight SQLite log of every run: context, recipe, and (once
available) measured outcome. This is the institutional-memory piece --
every etch attempt across every material lands in one place instead of
scattered lab notebooks / spreadsheets.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Optional

import pandas as pd

from etch_optimizer.schema import Run

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    trial_index INTEGER,
    created_ts REAL,
    operator TEXT,
    tool_id TEXT,
    status TEXT,
    context_json TEXT,
    recipe_json TEXT,
    normalized_json TEXT,
    measurement_json TEXT
);
"""


def init_db(db_path: str | Path) -> None:
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.execute(SCHEMA)


def insert_run(db_path: str | Path, run: Run) -> None:
    from dataclasses import asdict

    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """INSERT OR REPLACE INTO runs
               (run_id, trial_index, created_ts, operator, tool_id, status,
                context_json, recipe_json, normalized_json, measurement_json)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                run.run_id,
                run.trial_index,
                run.created_ts,
                run.operator,
                run.tool_id,
                run.status,
                json.dumps(asdict(run.context)),
                json.dumps(asdict(run.recipe)),
                json.dumps(asdict(run.normalized)),
                json.dumps(asdict(run.measurement)) if run.measurement else None,
            ),
        )


def update_measurement(db_path: str | Path, run_id: str, measurement_dict: dict, status: str = "measured") -> None:
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "UPDATE runs SET measurement_json = ?, status = ? WHERE run_id = ?",
            (json.dumps(measurement_dict), status, run_id),
        )


def get_run(db_path: str | Path, run_id: str) -> Optional[dict]:
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
        return dict(row) if row else None


def fetch_all_runs_df(db_path: str | Path) -> pd.DataFrame:
    """Flatten the whole log into one tidy DataFrame for analysis/plotting."""
    with sqlite3.connect(db_path) as conn:
        raw = pd.read_sql_query("SELECT * FROM runs", conn)

    if raw.empty:
        return raw

    records = []
    for _, row in raw.iterrows():
        rec = {
            "run_id": row["run_id"],
            "trial_index": row["trial_index"],
            "created_ts": row["created_ts"],
            "operator": row["operator"],
            "tool_id": row["tool_id"],
            "status": row["status"],
        }
        rec.update({f"ctx_{k}": v for k, v in json.loads(row["context_json"]).items()})
        rec.update({f"recipe_{k}": v for k, v in json.loads(row["recipe_json"]).items()})
        rec.update({f"norm_{k}": v for k, v in json.loads(row["normalized_json"]).items()})
        if row["measurement_json"]:
            m = json.loads(row["measurement_json"])
            if m.get("sidewall_angle_deg") is not None:
                m["sidewall_angle_error_deg"] = abs(90.0 - m["sidewall_angle_deg"])
            rec.update({f"meas_{k}": v for k, v in m.items()})
        records.append(rec)

    return pd.DataFrame.from_records(records)
