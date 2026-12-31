
"""AutoRoute Pro v0.11.1 — SQLite mission database."""

import argparse
import csv
import hashlib
import io
import json
import re
import sqlite3
import time

from contextlib import closing
from pathlib import Path


# ==========================================
# DATABASE SETTINGS
# ==========================================

BASE_DIR = Path(__file__).resolve().parent

DATABASE = BASE_DIR / "autoroute.db"


# ==========================================
# DATABASE TABLES AND VIEWS
# ==========================================

SCHEMA = """

CREATE TABLE IF NOT EXISTS missions (

    mission_id TEXT PRIMARY KEY,
    timestamp TEXT,
    status TEXT,
    total_orders INTEGER,
    completed_orders INTEGER,
    weight_kg REAL,
    duration_seconds REAL,
    energy_points REAL,
    robots_docked INTEGER,
    source_folder TEXT,
    fingerprint TEXT NOT NULL,
    raw_summary TEXT

);


CREATE TABLE IF NOT EXISTS telemetry (

    mission_id TEXT NOT NULL
        REFERENCES missions(mission_id),

    sample_no INTEGER NOT NULL,
    timestamp TEXT,
    robot_id TEXT NOT NULL,
    x INTEGER,
    y INTEGER,
    battery_percent REAL,
    status TEXT,
    cargo TEXT,
    steps INTEGER,
    energy_points REAL,
    deliveries INTEGER,
    weight_kg REAL,
    waits INTEGER,
    reroutes INTEGER,
    charging_sessions INTEGER,
    raw_row TEXT,

    PRIMARY KEY (mission_id, sample_no)

);


CREATE TABLE IF NOT EXISTS events (

    mission_id TEXT NOT NULL
        REFERENCES missions(mission_id),

    event_no INTEGER NOT NULL,
    timestamp TEXT,
    robot_id TEXT,
    event TEXT,
    description TEXT,
    order_id TEXT,

    PRIMARY KEY (mission_id, event_no)

);


CREATE TABLE IF NOT EXISTS service_history (

    service_id TEXT PRIMARY KEY,
    timestamp TEXT,
    robot_id TEXT,
    service TEXT,
    baseline_json TEXT

);


CREATE INDEX IF NOT EXISTS idx_telemetry_robot

ON telemetry(mission_id, robot_id, sample_no);


CREATE INDEX IF NOT EXISTS idx_events_type

ON events(event, mission_id);


CREATE VIEW IF NOT EXISTS robot_performance AS

SELECT

    t.mission_id,
    t.robot_id,
    t.deliveries,
    t.steps,
    t.energy_points,
    t.weight_kg,
    t.waits,
    t.reroutes,
    t.charging_sessions,

    t.battery_percent AS final_battery_percent

FROM telemetry t

WHERE t.sample_no = (

    SELECT MAX(s.sample_no)

    FROM telemetry s

    WHERE s.mission_id = t.mission_id

    AND s.robot_id = t.robot_id

);


CREATE VIEW IF NOT EXISTS fault_events AS

SELECT *

FROM events

WHERE event IN (
    'FAULT_DETECTED',
    'FAULT_RECOVERED'
);


CREATE VIEW IF NOT EXISTS maintenance_events AS

SELECT *

FROM events

WHERE event LIKE 'MAINTENANCE_%';


CREATE VIEW IF NOT EXISTS order_events AS

SELECT *

FROM events

WHERE order_id IS NOT NULL;

"""


# ==========================================
# CONNECT TO DATABASE
# ==========================================

def connect():

    db = sqlite3.connect(
        DATABASE,
        timeout=15
    )

    db.execute(
        "PRAGMA foreign_keys = ON"
    )

    db.executescript(SCHEMA)

    return db


# ==========================================
# READ AND VALIDATE CSV FILES
# ==========================================

def parse_csv(data, required):

    reader = csv.DictReader(

        io.StringIO(
            data.decode("utf-8-sig")
        )

    )

    if not set(required).issubset(
        reader.fieldnames or []
    ):

        raise ValueError(
            f"Missing CSV columns: {required}"
        )

    rows = list(reader)

    if any(

        None in row
        or None in row.values()

        for row in rows

    ):

        raise ValueError(
            "Incomplete CSV row"
        )

    return rows


def num(row, key):

    value = row.get(key, "")

    if value is None or value.strip() == "":

        return None

    return float(value)


def order_id(description):

    match = re.search(
        r"\bINV\d+\b",
        description or "",
        re.I
    )

    return (
        match.group().upper()
        if match else None
    )


# ==========================================
# IMPORT MISSION LOGS
# ==========================================

def import_mission(db, folder, seen):

    names = (

        "mission_summary.csv",

        "robot_telemetry.csv",

        "mission_events.csv"

    )

    files = [

        (folder / name).read_bytes()

        for name in names

    ]


    summaries = parse_csv(

        files[0],

        (
            "Mission ID",
            "Mission Status",
            "Total Orders",
            "Completed Orders",
            "Mission Duration Seconds"
        )

    )

    if not summaries:

        return False

    s = summaries[-1]

    mid = s["Mission ID"].strip()

    if not mid:

        raise ValueError(
            "Missing mission ID"
        )

    if mid in seen:

        return False

    seen.add(mid)


    # ======================================
    # DUPLICATE PREVENTION
    # ======================================

    fingerprint = hashlib.sha256(

        b"".join(

            hashlib.sha256(data).digest()

            for data in files

        )

    ).hexdigest()


    old = db.execute(

        """
        SELECT fingerprint
        FROM missions
        WHERE mission_id=?
        """,

        (mid,)

    ).fetchone()

    if old and old[0] == fingerprint:

        return False


    telemetry = parse_csv(

        files[1],

        (
            "Robot ID",
            "Status",
            "Position X",
            "Position Y",
            "Battery Percentage",
            "Deliveries"
        )

    )

    events = parse_csv(

        files[2],

        (
            "Event",
            "Description"
        )

    )

    if not telemetry or any(

        not row["Robot ID"]

        for row in telemetry

    ):

        raise ValueError(
            "Missing robot telemetry"
        )


    # ======================================
    # SAVE MISSION RECORD
    # ======================================

    with db:

        db.execute(

            """

            INSERT INTO missions

            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)

            ON CONFLICT(mission_id)

            DO UPDATE SET

                timestamp=excluded.timestamp,
                status=excluded.status,
                total_orders=excluded.total_orders,
                completed_orders=excluded.completed_orders,
                weight_kg=excluded.weight_kg,
                duration_seconds=excluded.duration_seconds,
                energy_points=excluded.energy_points,
                robots_docked=excluded.robots_docked,
                source_folder=excluded.source_folder,
                fingerprint=excluded.fingerprint,
                raw_summary=excluded.raw_summary

            """,

            (

                mid,

                s.get("Timestamp"),

                s["Mission Status"],

                num(s, "Total Orders"),

                num(s, "Completed Orders"),

                num(s, "Total Weight"),

                num(s, "Mission Duration Seconds"),

                num(s, "Total Energy Used"),

                num(s, "Robots Docked"),

                str(folder),

                fingerprint,

                json.dumps(s)

            )

        )


        # Replace imported rows for this mission
        # only when the source logs have changed.

        db.execute(

            "DELETE FROM telemetry WHERE mission_id=?",

            (mid,)

        )

        db.execute(

            "DELETE FROM events WHERE mission_id=?",

            (mid,)

        )


        # ==================================
        # SAVE ROBOT TELEMETRY
        # ==================================

        db.executemany(

            """

            INSERT INTO telemetry

            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)

            """,

            [

                (

                    mid,

                    i,

                    r.get("Timestamp"),

                    r["Robot ID"],

                    num(r, "Position X"),

                    num(r, "Position Y"),

                    num(r, "Battery Percentage"),

                    r["Status"],

                    r.get("Cargo"),

                    num(r, "Steps"),

                    num(r, "Energy Used"),

                    num(r, "Deliveries"),

                    num(r, "Weight Transported"),

                    num(r, "Waits"),

                    num(r, "Reroutes"),

                    num(r, "Charging Sessions"),

                    json.dumps(r)

                )

                for i, r in enumerate(
                    telemetry,
                    1
                )

            ]

        )


        # ==================================
        # SAVE MISSION EVENTS
        # ==================================

        db.executemany(

            """

            INSERT INTO events

            VALUES (?,?,?,?,?,?,?)

            """,

            [

                (

                    mid,

                    i,

                    e.get("Timestamp"),

                    e.get("Robot ID"),

                    e["Event"],

                    e["Description"],

                    order_id(e["Description"])

                )

                for i, e in enumerate(
                    events,
                    1
                )

            ]

        )

    return True


# ==========================================
# IMPORT MAINTENANCE HISTORY
# ==========================================

def import_service_history(db):

    path = (

        BASE_DIR /
        "maintenance_history.json"

    )

    if not path.exists():

        return

    entries = json.loads(

        path.read_text(
            encoding="utf-8"
        )

    )

    with db:

        for entry in entries:

            raw = json.dumps(
                entry,
                sort_keys=True
            )

            service_id = hashlib.sha256(

                raw.encode()

            ).hexdigest()

            db.execute(

                """

                INSERT OR IGNORE INTO service_history

                VALUES (?,?,?,?,?)

                """,

                (

                    service_id,

                    entry["timestamp"],

                    entry["robot_id"],

                    entry["service"],

                    json.dumps(
                        entry["baseline"]
                    )

                )

            )


# ==========================================
# AUTOMATIC DATABASE SYNCHRONISATION
# ==========================================

def sync_database():

    updated = 0

    warnings = []

    seen = set()

    with closing(connect()) as db:

        summaries = sorted(

            BASE_DIR.rglob(
                "mission_summary.csv"
            ),

            key=lambda p: p.stat().st_mtime,

            reverse=True

        )

        for path in summaries:

            try:

                updated += int(

                    import_mission(
                        db,
                        path.parent,
                        seen
                    )

                )

            except (
                OSError,
                ValueError,
                KeyError,
                sqlite3.Error
            ) as error:

                warnings.append(

                    f"{path.parent.name}: {error}"

                )

        try:

            import_service_history(db)

        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
            sqlite3.Error
        ) as error:

            warnings.append(
                f"Service history: {error}"
            )

    return updated, warnings


# ==========================================
# TERMINAL DATABASE REPORT
# ==========================================

def show_summary():

    with closing(connect()) as db:

        for name in (

            "missions",

            "telemetry",

            "events",

            "service_history"

        ):

            count = db.execute(

                f"SELECT COUNT(*) FROM {name}"

            ).fetchone()[0]

            print(
                f"{name}: {count}"
            )

        print(
            "\nCompleted-mission robot performance:"
        )

        for row in db.execute(

            """

            SELECT

                r.robot_id,

                SUM(r.deliveries),

                ROUND(

                    SUM(r.energy_points) /

                    NULLIF(
                        SUM(r.deliveries),
                        0
                    ),

                    2

                )

            FROM robot_performance r

            JOIN missions m USING(mission_id)

            WHERE m.status = 'Mission completed'

            GROUP BY r.robot_id

            """

        ):

            print(

                f"{row[0]} | "

                f"Deliveries: {row[1]} | "

                f"Energy/delivery: {row[2]}"

            )


# ==========================================
# STREAMLIT DATABASE DASHBOARD
# ==========================================

def dashboard():

    import pandas as pd
    import streamlit as st

    st.set_page_config(

        page_title="AutoRoute | Database",

        layout="wide"

    )

    st.title(
        "AutoRoute | SQLite Analytics"
    )


    @st.fragment(run_every=5)

    def viewer():

        updated, warnings = sync_database()

        st.caption(

            f"Database refreshed | "

            f"{updated} missions updated"

        )

        for warning in warnings:

            st.warning(warning)

        with closing(connect()) as db:


            # ==============================
            # DATABASE KPIs
            # ==============================

            cols = st.columns(4)

            for col, table in zip(

                cols,

                (
                    "missions",
                    "telemetry",
                    "events",
                    "service_history"
                )

            ):

                count = db.execute(

                    f"SELECT COUNT(*) FROM {table}"

                ).fetchone()[0]

                col.metric(

                    table.replace("_", " ").title(),

                    count

                )


            # ==============================
            # INTERACTIVE SQL TABLE VIEWER
            # ==============================

            table = st.selectbox(

                "Data table",

                [

                    "missions",

                    "robot_performance",

                    "telemetry",

                    "events",

                    "fault_events",

                    "maintenance_events",

                    "order_events",

                    "service_history"

                ]

            )

            df = pd.read_sql_query(

                f"SELECT * FROM {table} LIMIT 5000",

                db

            )

            st.dataframe(

                df.drop(

                    columns=[
                        "raw_summary",
                        "raw_row",
                        "fingerprint"
                    ],

                    errors="ignore"

                ),

                use_container_width=True,

                hide_index=True

            )

            st.caption(

                "Preview limited to 5,000 rows. "
                "The database retains all records."

            )


            # ==============================
            # HISTORICAL PERFORMANCE CHARTS
            # ==============================

            st.subheader(
                "Historical deliveries and energy"
            )

            history = pd.read_sql_query(

                """

                SELECT

                    r.robot_id AS Robot,

                    SUM(r.deliveries) AS Deliveries,

                    SUM(r.energy_points) AS Energy

                FROM robot_performance r

                JOIN missions USING(mission_id)

                WHERE missions.status = 'Mission completed'

                GROUP BY r.robot_id

                """,

                db

            )

            if not history.empty:

                left, right = st.columns(2)

                left.bar_chart(

                    history.set_index(
                        "Robot"
                    )["Deliveries"]

                )

                right.bar_chart(

                    history.set_index(
                        "Robot"
                    )["Energy"]

                )

    viewer()


# ==========================================
# START PROGRAM
# ==========================================

def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--watch",
        action="store_true"
    )

    parser.add_argument(
        "--dashboard",
        action="store_true"
    )

    args = parser.parse_args()

    if args.dashboard:

        dashboard()

        return

    try:

        while True:

            updated, warnings = sync_database()

            print(
                f"\nDatabase: {DATABASE}"
            )

            print(
                f"Updated missions: {updated}"
            )

            for warning in warnings:

                print(
                    f"WARNING: {warning}"
                )

            show_summary()

            if not args.watch:

                break

            time.sleep(5)

    except KeyboardInterrupt:

        print(
            "\nDatabase synchronization stopped."
        )


if __name__ == "__main__":

    main()
