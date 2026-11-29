from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
SQL = ROOT / "sql"
DB = ROOT / "data" / "lingo.duckdb"


def connect(path: Path = DB) -> duckdb.DuckDBPyConnection:
    if not Path(path).exists():
        from .simulate import write
        write(Path(path).parent)
    return duckdb.connect(str(path), read_only=True)


def query(con, name: str, **params) -> pd.DataFrame:
    sql = (SQL / name).read_text()
    for k, v in params.items():
        sql = sql.replace("{" + k + "}", str(v))
    return con.execute(sql).df()
