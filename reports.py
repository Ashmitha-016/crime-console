"""
Community reports: users flag grid squares, not individuals.
A square with more than THRESHOLD distinct reporters in the last
REPORT_WINDOW_DAYS appears as a community hotspot, pending moderator review.
"""
import math
from datetime import datetime, timedelta

from auth import conn

CELL = 0.005                 # about 550 m of latitude
REPORT_WINDOW_DAYS = 30
THRESHOLD = 5                # more than this many distinct users flags a square
CATEGORIES = [
    "Suspicious vehicle",
    "Loitering or lookout",
    "Break-in attempt",
    "Suspicious activity (area)",
    "Other",
]


def init_reports():
    with conn() as c:
        c.execute(
            """CREATE TABLE IF NOT EXISTS reports (
                username TEXT NOT NULL,
                cell_lat REAL NOT NULL,
                cell_lon REAL NOT NULL,
                category TEXT NOT NULL,
                created TEXT NOT NULL,
                PRIMARY KEY (username, cell_lat, cell_lon)
            )"""
        )
        c.execute(
            """CREATE TABLE IF NOT EXISTS cell_status (
                cell_lat REAL NOT NULL,
                cell_lon REAL NOT NULL,
                status TEXT NOT NULL,
                reviewed_by TEXT,
                reviewed_at TEXT,
                PRIMARY KEY (cell_lat, cell_lon)
            )"""
        )


def to_cell(lat: float, lon: float):
    """Return the south-west corner of the square containing the point."""
    return (
        round(math.floor(lat / CELL) * CELL, 4),
        round(math.floor(lon / CELL) * CELL, 4),
    )


def submit_report(username: str, lat: float, lon: float, category: str):
    cl, co = to_cell(lat, lon)
    now = datetime.utcnow().isoformat(timespec="seconds")
    with conn() as c:
        # One report per user per square; resubmitting updates it rather than adding a vote
        c.execute(
            """INSERT INTO reports (username, cell_lat, cell_lon, category, created)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(username, cell_lat, cell_lon)
               DO UPDATE SET category = excluded.category, created = excluded.created""",
            (username, cl, co, category, now),
        )


def community_cells():
    """Squares with more than THRESHOLD distinct reporters in the window, excluding dismissed ones."""
    cutoff = (datetime.utcnow() - timedelta(days=REPORT_WINDOW_DAYS)).isoformat(timespec="seconds")
    with conn() as c:
        rows = c.execute(
            """SELECT r.cell_lat, r.cell_lon,
                      COUNT(DISTINCT r.username) AS reporters,
                      GROUP_CONCAT(DISTINCT r.category) AS categories,
                      MAX(r.created) AS last_report,
                      s.status AS status
               FROM reports r
               LEFT JOIN cell_status s
                 ON s.cell_lat = r.cell_lat AND s.cell_lon = r.cell_lon
               WHERE r.created >= ?
               GROUP BY r.cell_lat, r.cell_lon""",
            (cutoff,),
        ).fetchall()

    out = []
    for r in rows:
        d = dict(r)
        if d["reporters"] <= THRESHOLD or d["status"] == "dismissed":
            continue
        d["status"] = d["status"] or "pending"
        out.append(d)
    return out


def set_status(cell_lat: float, cell_lon: float, status: str, moderator: str):
    with conn() as c:
        c.execute(
            """INSERT INTO cell_status (cell_lat, cell_lon, status, reviewed_by, reviewed_at)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(cell_lat, cell_lon)
               DO UPDATE SET status = excluded.status,
                             reviewed_by = excluded.reviewed_by,
                             reviewed_at = excluded.reviewed_at""",
            (cell_lat, cell_lon, status, moderator, datetime.utcnow().isoformat(timespec="seconds")),
        )