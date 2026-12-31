
"""AutoRoute Pro — Engineering Validation and Testing."""

import csv
import io
import tempfile
import unittest

from contextlib import closing, redirect_stdout

from pathlib import Path

from unittest.mock import patch

from fleet_pro import (
    FleetController,
    WIDTH,
    HEIGHT,
    OBSTACLES,
    MAX_BATTERY,
    MAX_PAYLOAD,
    TOTAL_ORDERS
)

from fleet_fault import (
    FaultFleet,
    RECOVERY_TICKS
)

import fleet_maintenance as maintenance

import fleet_database as database


# ==========================================
# VALIDATION SETTINGS
# ==========================================

REPORT_FILE = Path(__file__).with_name(
    "AutoRoute_Validation_Report.csv"
)

MAX_TEST_TICKS = 2000


# ==========================================
# CREATE TEST CSV FILES
# ==========================================

def write_csv(path, rows):

    with path.open(
        "w",
        newline="",
        encoding="utf-8"
    ) as file:

        writer = csv.DictWriter(

            file,

            fieldnames=list(rows[0])

        )

        writer.writeheader()

        writer.writerows(rows)


# ==========================================
# RUN ISOLATED TEST MISSION
# ==========================================

def run_isolated_mission():

    # Prevent test data entering
    # actual maintenance history.

    with patch.object(
        maintenance,
        "find_missions",
        return_value={}
    ), patch.object(
        maintenance,
        "collect_robot_data",
        return_value={}
    ), patch.object(
        maintenance,
        "load_history",
        return_value=[]
    ), patch.object(
        maintenance,
        "save_history"
    ), redirect_stdout(io.StringIO()):

        fleet = maintenance.MaintenanceFleet(
            demo=True
        )

        snapshots = []

        collisions = []

        original_move = fleet.move


        def check_positions():

            positions = [

                r.position

                for r in fleet.robots

            ]

            if len(set(positions)) != len(positions):

                collisions.append(
                    (fleet.tick, positions)
                )


        def watched_move(
            r,
            goal,
            reserve=0
        ):

            result = original_move(
                r,
                goal,
                reserve
            )

            check_positions()

            return result


        fleet.move = watched_move

        check_positions()


        for _ in range(MAX_TEST_TICKS):

            fleet.update()

            check_positions()

            for r in fleet.robots:

                snapshots.append({

                    "battery": r.battery,

                    "position": r.position,

                    "payload": (

                        r.order["weight"]

                        if r.cargo is not None
                        and r.order

                        else 0

                    )

                })

            if fleet.status in (

                "Mission completed",

                "Traffic stalled"

            ):

                break

        return (
            fleet,
            snapshots,
            collisions
        )


# ==========================================
# ENGINEERING TEST SUITE
# ==========================================

class AutoRouteTests(unittest.TestCase):


    @classmethod
    def setUpClass(cls):

        (
            cls.fleet,
            cls.samples,
            cls.collisions
        ) = run_isolated_mission()


    # ======================================
    # T01 — ROBOT INITIALISATION
    # ======================================

    def test_T01_exactly_three_robots(self):

        fleet = FleetController()

        self.assertEqual(
            len(fleet.robots),
            3
        )

        self.assertEqual(

            len({
                r.robot_id
                for r in fleet.robots
            }),

            3

        )


    # ======================================
    # T02 — OBSTACLE AVOIDANCE
    # ======================================

    def test_T02_no_obstacle_collisions(self):

        self.assertTrue(self.samples)

        for robot in self.fleet.robots:

            for x, y in robot.movement_history:

                self.assertTrue(

                    0 <= x < WIDTH

                    and

                    0 <= y < HEIGHT

                )

                self.assertNotIn(
                    (x, y),
                    OBSTACLES
                )


    # ======================================
    # T03 — ROBOT COLLISION AVOIDANCE
    # ======================================

    def test_T03_no_robot_collisions(self):

        self.assertTrue(self.samples)

        self.assertEqual(

            self.collisions,

            [],

            f"Collision observations: {self.collisions}"

        )


    # ======================================
    # T04 — BATTERY LIMITS
    # ======================================

    def test_T04_battery_limits(self):

        self.assertTrue(self.samples)

        for sample in self.samples:

            self.assertGreaterEqual(
                sample["battery"],
                0
            )

            self.assertLessEqual(
                sample["battery"],
                MAX_BATTERY
            )


    # ======================================
    # T05 — PAYLOAD LIMITS
    # ======================================

    def test_T05_payload_limits(self):

        for sample in self.samples:

            self.assertLessEqual(

                sample["payload"],

                MAX_PAYLOAD

            )

        fleet = FleetController()

        robot = fleet.robots[0]

        order = dict(fleet.orders[0])

        order["weight"] = MAX_PAYLOAD + 1

        fleet.orders = [order]

        fleet.assign(robot)

        self.assertIsNone(robot.order)

        self.assertEqual(

            order["status"],

            "Pending"

        )


    # ======================================
    # T06 — PRIORITY ALLOCATION
    # ======================================

    def test_T06_priority_allocation(self):

        fleet = FleetController()

        robot = fleet.robots[0]

        normal = dict(fleet.orders[0])

        urgent = dict(fleet.orders[0])

        normal["id"] = "NORMAL-TEST"

        normal["priority"] = "Normal"

        urgent["id"] = "URGENT-TEST"

        urgent["priority"] = "Urgent"

        fleet.orders = [

            normal,

            urgent

        ]

        fleet.assign(robot)

        self.assertIs(
            robot.order,
            urgent
        )

        self.assertEqual(
            urgent["status"],
            "Assigned"
        )

        self.assertEqual(
            normal["status"],
            "Pending"
        )


    # ======================================
    # T07 — DEDICATED CHARGERS
    # ======================================

    def test_T07_dedicated_chargers(self):

        fleet = FleetController()

        chargers = {

            r.charger

            for r in fleet.robots

        }

        self.assertEqual(
            len(chargers),
            3
        )

        for robot in fleet.robots:

            distance = (

                abs(
                    robot.home[0]
                    - robot.charger[0]
                )

                +

                abs(
                    robot.home[1]
                    - robot.charger[1]
                )

            )

            self.assertEqual(
                distance,
                1
            )

            self.assertNotIn(

                robot.charger,

                fleet.restricted(robot)

            )

            self.assertTrue(

                (
                    chargers - {robot.charger}
                ).issubset(

                    fleet.restricted(robot)

                )

            )

        for robot in self.fleet.robots:

            self.assertGreater(

                robot.charging_sessions,

                0

            )

            self.assertIn(

                robot.charger,

                robot.movement_history

            )


    # ======================================
    # T08 — FAULT IMMOBILISATION
    # ======================================

    def test_T08_fault_stops_robot(self):

        fleet = FaultFleet()

        robot = fleet.robots[0]

        with redirect_stdout(
            io.StringIO()
        ):

            self.assertTrue(

                fleet.inject_fault(

                    robot.robot_id,

                    "Motor failure"

                )

            )

            start = robot.position

            for _ in range(

                min(
                    5,
                    RECOVERY_TICKS - 1
                )

            ):

                fleet.update()

                self.assertEqual(

                    robot.position,

                    start

                )

                self.assertIn(

                    robot.robot_id,

                    fleet.faults

                )


    # ======================================
    # T09 — AUTOMATIC FAULT RECOVERY
    # ======================================

    def test_T09_automatic_fault_recovery(self):

        fleet = FaultFleet()

        robot = fleet.robots[0]

        with redirect_stdout(
            io.StringIO()
        ):

            self.assertTrue(

                fleet.inject_fault(

                    robot.robot_id,

                    "Navigation failure"

                )

            )

            for _ in range(
                RECOVERY_TICKS + 1
            ):

                fleet.update()

        self.assertNotIn(

            robot.robot_id,

            fleet.faults

        )

        self.assertEqual(

            fleet.recovered_faults,

            1

        )


    # ======================================
    # T10 — AUTOMATED MAINTENANCE
    # ======================================

    def test_T10_maintenance_scheduling(self):

        for robot in self.fleet.robots:

            rid = robot.robot_id

            self.assertGreaterEqual(

                self.fleet.service_counts[rid],

                1

            )

            self.assertIn(

                maintenance.MAINTENANCE_BAYS[rid],

                robot.movement_history

            )

            self.assertIn(

                rid,

                [

                    entry["robot_id"]

                    for entry in
                    self.fleet.pending_history

                ]

            )

        self.assertEqual(

            self.fleet.maintenance,

            {}

        )

        self.assertIsNone(
            self.fleet.service_owner
        )


    # ======================================
    # T11 — MISSION COMPLETION
    # ======================================

    def test_T11_all_deliveries_completed(self):

        self.assertEqual(

            TOTAL_ORDERS,

            21

        )

        self.assertEqual(

            self.fleet.completed(),

            TOTAL_ORDERS

        )

        self.assertEqual(

            self.fleet.status,

            "Mission completed"

        )

        self.assertFalse(

            self.fleet.future_orders

        )


    # ======================================
    # T12 — FINAL ROBOT DOCKING
    # ======================================

    def test_T12_all_robots_docked(self):

        self.assertEqual(

            self.fleet.docked(),

            3

        )

        for robot in self.fleet.robots:

            self.assertEqual(

                robot.status,

                "Docked"

            )

            self.assertEqual(

                robot.position,

                robot.home

            )


    # ======================================
    # T13 — DATABASE DUPLICATE PREVENTION
    # ======================================

    def test_T13_database_duplicate_prevention(self):

        with tempfile.TemporaryDirectory() as tmp:

            root = Path(tmp)

            folder = root / "test_mission"

            folder.mkdir()


            write_csv(

                folder / "mission_summary.csv",

                [{

                    "Mission ID": "TEST-001",

                    "Mission Status": "Mission completed",

                    "Total Orders": 21,

                    "Completed Orders": 21,

                    "Mission Duration Seconds": 40,

                    "Robots Docked": 3

                }]

            )


            write_csv(

                folder / "robot_telemetry.csv",

                [{

                    "Robot ID": "AMR-001",

                    "Status": "Docked",

                    "Position X": 0,

                    "Position Y": 0,

                    "Battery Percentage": 98.75,

                    "Deliveries": 7

                }]

            )


            write_csv(

                folder / "mission_events.csv",

                [{

                    "Robot ID": "AMR-001",

                    "Event": "DELIVERY_COMPLETED",

                    "Description": "Delivered INV001"

                }]

            )


            with patch.object(

                database,

                "BASE_DIR",

                root

            ), patch.object(

                database,

                "DATABASE",

                root / "test.db"

            ):

                self.assertEqual(

                    database.sync_database(),

                    (1, [])

                )

                self.assertEqual(

                    database.sync_database(),

                    (0, [])

                )


                with closing(
                    database.connect()
                ) as db:

                    for table in (

                        "missions",

                        "telemetry",

                        "events"

                    ):

                        count = db.execute(

                            f"SELECT COUNT(*) FROM {table}"

                        ).fetchone()[0]

                        self.assertEqual(
                            count,
                            1
                        )


# ==========================================
# AUTOMATED VALIDATION REPORT
# ==========================================

class ValidationResult(unittest.TextTestResult):


    def __init__(
        self,
        *args,
        **kwargs
    ):

        super().__init__(
            *args,
            **kwargs
        )

        self.records = []


    def record(
        self,
        test,
        status,
        details=""
    ):

        self.records.append([

            test.id(),

            status,

            details

        ])


    def addSuccess(self, test):

        super().addSuccess(test)

        self.record(
            test,
            "PASS"
        )


    def addFailure(self, test, err):

        super().addFailure(
            test,
            err
        )

        self.record(

            test,

            "FAIL",

            self._exc_info_to_string(
                err,
                test
            )

        )


    def addError(self, test, err):

        super().addError(
            test,
            err
        )

        self.record(

            test,

            "ERROR",

            self._exc_info_to_string(
                err,
                test
            )

        )


    def addSkip(self, test, reason):

        super().addSkip(
            test,
            reason
        )

        self.record(

            test,

            "SKIP",

            reason

        )


# ==========================================
# RUN ALL ENGINEERING TESTS
# ==========================================

def main():

    suite = (
        unittest.defaultTestLoader
        .loadTestsFromTestCase(
            AutoRouteTests
        )
    )

    runner = unittest.TextTestRunner(

        verbosity=2,

        resultclass=ValidationResult

    )

    result = runner.run(suite)


    # ======================================
    # EXPORT RESULTS TO CSV
    # ======================================

    try:

        with REPORT_FILE.open(

            "w",

            newline="",

            encoding="utf-8-sig"

        ) as file:

            writer = csv.writer(file)

            writer.writerow([

                "Test",

                "Result",

                "Details"

            ])

            writer.writerows(
                result.records
            )

        print(

            f"\nValidation report: {REPORT_FILE}"

        )

    except PermissionError:

        print(

            "\nClose the validation CSV in Excel "
            "and rerun the tests."

        )

        raise SystemExit(1)


    passed = sum(

        row[1] == "PASS"

        for row in result.records

    )

    print(f"Passed: {passed}")

    print(f"Failures: {len(result.failures)}")

    print(f"Errors: {len(result.errors)}")

    print(f"Skipped: {len(result.skipped)}")

    raise SystemExit(

        0 if result.wasSuccessful()

        else 1

    )


# ==========================================
# START PROGRAM
# ==========================================

if __name__ == "__main__":

    main()
