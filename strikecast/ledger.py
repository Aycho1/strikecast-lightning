"""Append-only record of every scored forecast, in SQLite."""
import json
import sqlite3
import threading


class Ledger:
    def __init__(self, path: str = ":memory:"):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.lock = threading.Lock()
        self.db.execute(
            "create table if not exists score (issue int, lead int, replayed int, body text,"
            " primary key (issue, lead))"
        )

    def add(self, row: dict) -> None:
        with self.lock, self.db:
            self.db.execute(
                "insert or ignore into score values (?,?,?,?)",
                (row["issue"], row["lead"], int(row["replayed"]), json.dumps(row)),
            )

    def rows(self, lead: int, since: int) -> list[dict]:
        with self.lock:
            q = "select body from score where lead=? and issue>=? order by issue"
            return [json.loads(b) for (b,) in self.db.execute(q, (lead, since))]


def summarise(rows: list[dict]) -> dict | None:
    if not rows:
        return None
    total = {k: sum(r[k] for r in rows) for k in ("sq_error", "sq_error_simple", "hits", "misses", "false_alarms")}
    h, m, f = total["hits"], total["misses"], total["false_alarms"]
    bins = [[sum(r[k][i] for r in rows) for k in ("bin_n", "bin_p", "bin_y")] for i in range(5)]
    return {
        "forecasts": len(rows),
        "replayed": sum(r["replayed"] for r in rows),
        "first": rows[0]["issue"],
        "last": rows[-1]["issue"],
        "error_vs_simple": 1 - total["sq_error"] / total["sq_error_simple"] if total["sq_error_simple"] else None,
        "caught": h / (h + m) if h + m else None,
        "correct_alarms": h / (h + f) if h + f else None,
        "reliability": [{"n": n, "said": p / n, "happened": y / n} if n else None for n, p, y in bins],
        "series": [
            {"issue": r["issue"], "replayed": r["replayed"], "gain": 1 - r["sq_error"] / r["sq_error_simple"]}
            for r in rows
            if r["sq_error_simple"]
        ],
    }
