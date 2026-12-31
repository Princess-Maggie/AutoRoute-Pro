
import csv
import json
import argparse

from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.chart import BarChart, Reference
from openpyxl.utils import get_column_letter


# ==========================================
# AUTOROUTE FLEET PRO
# PREDICTIVE MAINTENANCE SYSTEM
# ==========================================

VERSION = "0.10.5"

BASE_DIR = Path(__file__).resolve().parent

HISTORY_FILE = BASE_DIR / "maintenance_history.json"

REPORT_FILE = BASE_DIR / "AutoRoute_Maintenance.xlsx"

WARNING_THRESHOLD = 70
SERVICE_THRESHOLD = 40


# ==========================================
# SIMULATED COMPONENT WEAR SETTINGS
# ==========================================

MOTOR_STEP_LIMIT = 2500
BATTERY_ENERGY_LIMIT = 10000
BATTERY_CHARGE_LIMIT = 60
SENSOR_STEP_LIMIT = 5000

MOTOR_FAULT_PENALTY = 6
SENSOR_FAULT_PENALTY = 8


# ==========================================
# FILE MANAGEMENT
# ==========================================

def read_csv(path):

    with open(
        path,
        "r",
        encoding="utf-8-sig",
        newline=""
    ) as file:

        return list(csv.DictReader(file))


def load_history():

    if not HISTORY_FILE.exists():
        return []

    with open(
        HISTORY_FILE,
        "r",
        encoding="utf-8"
    ) as file:

        return json.load(file)


def save_history(history):

    temporary = HISTORY_FILE.with_suffix(".tmp")

    with open(
        temporary,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(history, file, indent=4)

    temporary.replace(HISTORY_FILE)


def empty_totals():

    return {
        "missions": 0,
        "seconds": 0,
        "steps": 0,
        "energy": 0,
        "charges": 0,
        "deliveries": 0,
        "faults": 0,
        "motor_faults": 0,
        "sensor_faults": 0
    }


def clamp(value):

    return round(
        max(0, min(100, value)),
        2
    )


# ==========================================
# FIND COMPLETED MISSIONS
# ==========================================

def find_missions():

    missions = {}

    for path in BASE_DIR.rglob(
        "mission_summary.csv"
    ):

        try:

            rows = read_csv(path)

            if not rows:
                continue

            summary = rows[-1]

            total_orders = float(
                summary["Total Orders"]
            )

            completed = float(
                summary["Completed Orders"]
            )

            docked = float(
                summary["Robots Docked"]
            )

            if total_orders <= 0:
                continue

            if completed != total_orders:
                continue

            if docked != 3:
                continue

            telemetry = (
                path.parent /
                "robot_telemetry.csv"
            )

            events = (
                path.parent /
                "mission_events.csv"
            )

            if not telemetry.exists():
                continue

            if not events.exists():
                continue

            mission_id = (
                summary.get("Mission ID")
                or str(path.parent)
            )

            modified = path.stat().st_mtime

            previous = missions.get(mission_id)

            if previous is None or (
                modified > previous["modified"]
            ):

                missions[mission_id] = {
                    "folder": path.parent,
                    "summary": summary,
                    "modified": modified
                }

        except (
            KeyError,
            ValueError,
            OSError
        ) as error:

            print(
                f"Skipped invalid mission: {error}"
            )

    return missions


# ==========================================
# COLLECT CUMULATIVE ROBOT DATA
# ==========================================

def collect_robot_data(missions):

    totals = {}

    for mission in missions.values():

        folder = mission["folder"]
        summary = mission["summary"]

        telemetry = read_csv(
            folder / "robot_telemetry.csv"
        )

        events = read_csv(
            folder / "mission_events.csv"
        )

        duration = float(
            summary["Mission Duration Seconds"]
        )

        final_rows = {}

        for row in telemetry:

            robot_id = row.get("Robot ID")

            if robot_id:
                final_rows[robot_id] = row

        mission_faults = {}

        for event in events:

            if event.get("Event") != "FAULT_DETECTED":
                continue

            robot_id = event.get("Robot ID")

            description = event.get(
                "Description",
                ""
            ).lower()

            if not robot_id:
                continue

            counts = mission_faults.setdefault(
                robot_id,
                {
                    "faults": 0,
                    "motor_faults": 0,
                    "sensor_faults": 0
                }
            )

            counts["faults"] += 1

            if "motor" in description:
                counts["motor_faults"] += 1

            if "sensor" in description:
                counts["sensor_faults"] += 1

        # Validate all three robot records before
        # including this mission in the totals.

        if len(final_rows) != 3:

            print(
                f"Skipped incomplete telemetry: {folder}"
            )

            continue

        mission_totals = {}

        try:

            for robot_id, row in final_rows.items():

                data = empty_totals()

                data["missions"] = 1
                data["seconds"] = duration

                data["steps"] = float(
                    row["Steps"]
                )

                data["energy"] = float(
                    row["Energy Used"]
                )

                data["charges"] = float(
                    row["Charging Sessions"]
                )

                data["deliveries"] = float(
                    row["Deliveries"]
                )

                faults = mission_faults.get(
                    robot_id,
                    {}
                )

                data["faults"] = faults.get(
                    "faults", 0
                )

                data["motor_faults"] = faults.get(
                    "motor_faults", 0
                )

                data["sensor_faults"] = faults.get(
                    "sensor_faults", 0
                )

                mission_totals[robot_id] = data

        except (KeyError, ValueError) as error:

            print(
                f"Skipped invalid telemetry: {error}"
            )

            continue

        for robot_id, data in mission_totals.items():

            current = totals.setdefault(
                robot_id,
                empty_totals()
            )

            for key, value in data.items():
                current[key] += value

    return totals


# ==========================================
# MAINTENANCE BASELINE
# ==========================================

def get_service_baseline(robot_id, history):

    for entry in reversed(history):

        if entry["robot_id"] == robot_id:
            return entry["baseline"]

    return empty_totals()


def get_usage_since_service(
    robot_id,
    totals,
    history
):

    baseline = get_service_baseline(
        robot_id,
        history
    )

    usage = {}

    for key in totals:

        difference = (
            totals[key] -
            baseline.get(key, 0)
        )

        if difference < 0:

            raise ValueError(
                f"Mission history missing for "
                f"{robot_id}. Restore older logs."
            )

        usage[key] = difference

    return usage


# ==========================================
# SIMULATED COMPONENT HEALTH
# ==========================================

def calculate_health(usage):

    motor_wear = (
        usage["steps"] /
        MOTOR_STEP_LIMIT * 100
    ) + (
        usage["motor_faults"] *
        MOTOR_FAULT_PENALTY
    )

    battery_wear = (
        usage["energy"] /
        BATTERY_ENERGY_LIMIT * 70
    ) + (
        usage["charges"] /
        BATTERY_CHARGE_LIMIT * 30
    )

    sensor_wear = (
        usage["steps"] /
        SENSOR_STEP_LIMIT * 100
    ) + (
        usage["sensor_faults"] *
        SENSOR_FAULT_PENALTY
    )

    motor_health = clamp(
        100 - motor_wear
    )

    battery_health = clamp(
        100 - battery_wear
    )

    sensor_health = clamp(
        100 - sensor_wear
    )

    overall_health = clamp(

        motor_health * 0.40 +

        battery_health * 0.35 +

        sensor_health * 0.25

    )

    weakest_health = min(
        motor_health,
        battery_health,
        sensor_health
    )

    return {
        "motor": motor_health,
        "battery": battery_health,
        "sensor": sensor_health,
        "overall": overall_health,
        "weakest": weakest_health
    }


# ==========================================
# MAINTENANCE PRIORITY
# ==========================================

def maintenance_status(health):

    if health <= SERVICE_THRESHOLD:
        return "MAINTENANCE REQUIRED"

    if health <= WARNING_THRESHOLD:
        return "INSPECTION RECOMMENDED"

    return "OPERATIONAL"


def risk_level(health):

    if health <= SERVICE_THRESHOLD:
        return "HIGH"

    if health <= WARNING_THRESHOLD:
        return "MODERATE"

    return "LOW"


# ==========================================
# ESTIMATE TIME BEFORE MAINTENANCE
# ==========================================

def estimate_remaining_missions(
    health,
    usage
):

    if health["weakest"] <= SERVICE_THRESHOLD:
        return 0

    missions = usage["missions"]

    if missions <= 0:
        return None

    estimates = []

    for component in [
        "motor",
        "battery",
        "sensor"
    ]:

        current_health = health[component]

        wear_rate = (
            100 - current_health
        ) / missions

        if wear_rate <= 0:
            continue

        remaining = (
            current_health -
            SERVICE_THRESHOLD
        ) / wear_rate

        estimates.append(
            max(0, remaining)
        )

    if not estimates:
        return None

    return round(
        min(estimates),
        2
    )


# ==========================================
# ASSESS INDIVIDUAL ROBOTS
# ==========================================

def assess_robot(
    robot_id,
    totals,
    history
):

    usage = get_usage_since_service(
        robot_id,
        totals,
        history
    )

    health = calculate_health(usage)

    remaining_missions = (
        estimate_remaining_missions(
            health,
            usage
        )
    )

    average_seconds = (

        usage["seconds"] /
        usage["missions"]

        if usage["missions"] > 0 else None

    )

    remaining_hours = (

        round(
            remaining_missions *
            average_seconds / 3600,
            4
        )

        if remaining_missions is not None
        and average_seconds is not None
        else None

    )

    if remaining_missions == 0:
        remaining_hours = 0

    weakest_component = min(

        ["motor", "battery", "sensor"],

        key=lambda component:
            health[component]

    )

    return {
        "robot_id": robot_id,
        "lifetime": totals,
        "usage": usage,
        "health": health,

        "status": maintenance_status(
            health["weakest"]
        ),

        "risk": risk_level(
            health["weakest"]
        ),

        "weakest_component": (
            weakest_component.title()
        ),

        "remaining_missions": (
            remaining_missions
        ),

        "remaining_hours": remaining_hours
    }


# ==========================================
# RECORD COMPLETED MAINTENANCE
# ==========================================

def record_service(
    robot_id,
    robot_totals,
    history
):

    if robot_id not in robot_totals:

        print("\nRobot ID not recognised.")

        print(
            "Available robots:",
            ", ".join(sorted(robot_totals))
        )

        return False

    history.append({
        "timestamp": datetime.now().isoformat(
            timespec="seconds"
        ),

        "robot_id": robot_id,

        "service": "Full component service",

        "baseline": dict(
            robot_totals[robot_id]
        )
    })

    save_history(history)

    print(
        f"\nMaintenance recorded for {robot_id}."
    )

    print("Component wear baseline reset.")
    print("Lifetime usage retained.")

    return True


# ==========================================
# EXCEL FORMATTING
# ==========================================

def format_sheet(sheet):

    sheet.freeze_panes = "A2"
    sheet.sheet_view.showGridLines = False

    for cell in sheet[1]:

        cell.font = Font(
            bold=True,
            color="FFFFFF"
        )

        cell.fill = PatternFill(
            fill_type="solid",
            fgColor="14283F"
        )

    sheet.row_dimensions[1].height = 25

    for column in sheet.columns:

        width = max(
            len(str(cell.value or ""))
            for cell in column
        )

        letter = get_column_letter(
            column[0].column
        )

        sheet.column_dimensions[
            letter
        ].width = min(
            max(width + 4, 16),
            65
        )


def health_colour(value):

    if value <= SERVICE_THRESHOLD:
        return "FFC7CE"

    if value <= WARNING_THRESHOLD:
        return "FFEB9C"

    return "C6EFCE"


# ==========================================
# GENERATE EXCEL MAINTENANCE REPORT
# ==========================================

def generate_report(
    assessments,
    history
):

    workbook = Workbook()

    dashboard = workbook.active
    dashboard.title = "Maintenance Dashboard"

    dashboard.append([
        "Robot",
        "Overall Health (%)",
        "Motor Health (%)",
        "Battery Health (%)",
        "Sensor Health (%)",
        "Risk",
        "Maintenance Status",
        "Weakest Component",
        "Missions Before Service",
        "Simulated Hours Before Service"
    ])

    for result in assessments:

        health = result["health"]

        dashboard.append([
            result["robot_id"],
            health["overall"],
            health["motor"],
            health["battery"],
            health["sensor"],
            result["risk"],
            result["status"],
            result["weakest_component"],

            result["remaining_missions"]
            if result["remaining_missions"]
            is not None else "N/A",

            result["remaining_hours"]
            if result["remaining_hours"]
            is not None else "N/A"
        ])

    for row in dashboard.iter_rows(
        min_row=2,
        min_col=2,
        max_col=5
    ):

        for cell in row:

            cell.fill = PatternFill(
                fill_type="solid",
                fgColor=health_colour(
                    cell.value
                )
            )

    # ======================================
    # LIFETIME ROBOT USAGE
    # ======================================

    lifetime = workbook.create_sheet(
        "Lifetime Usage"
    )

    lifetime.append([
        "Robot",
        "Completed Missions",
        "Mission Exposure Hours",
        "Total Movements",
        "Energy Used",
        "Charging Sessions",
        "Deliveries",
        "Total Faults",
        "Motor Faults",
        "Sensor Faults"
    ])

    for result in assessments:

        usage = result["lifetime"]

        lifetime.append([
            result["robot_id"],
            usage["missions"],
            round(usage["seconds"] / 3600, 4),
            usage["steps"],
            usage["energy"],
            usage["charges"],
            usage["deliveries"],
            usage["faults"],
            usage["motor_faults"],
            usage["sensor_faults"]
        ])

    # ======================================
    # USAGE SINCE LAST MAINTENANCE
    # ======================================

    current = workbook.create_sheet(
        "Since Last Service"
    )

    current.append([
        "Robot",
        "Missions",
        "Movements",
        "Energy Used",
        "Charging Sessions",
        "Faults"
    ])

    for result in assessments:

        usage = result["usage"]

        current.append([
            result["robot_id"],
            usage["missions"],
            usage["steps"],
            usage["energy"],
            usage["charges"],
            usage["faults"]
        ])

    # ======================================
    # MAINTENANCE HISTORY
    # ======================================

    service_sheet = workbook.create_sheet(
        "Service History"
    )

    service_sheet.append([
        "Date",
        "Robot",
        "Maintenance Type",
        "Lifetime Movements at Service"
    ])

    for entry in history:

        service_sheet.append([
            entry["timestamp"],
            entry["robot_id"],
            entry["service"],
            entry["baseline"]["steps"]
        ])

    # ======================================
    # ENGINEERING MODEL ASSUMPTIONS
    # ======================================

    model = workbook.create_sheet(
        "Model Assumptions"
    )

    model.append([
        "Parameter",
        "Value",
        "Description"
    ])

    model.append([
        "Motor Step Limit",
        MOTOR_STEP_LIMIT,
        "Illustrative wear reference"
    ])

    model.append([
        "Battery Energy Limit",
        BATTERY_ENERGY_LIMIT,
        "Simulated battery points"
    ])

    model.append([
        "Battery Charging Limit",
        BATTERY_CHARGE_LIMIT,
        "Charging sessions, not full cycles"
    ])

    model.append([
        "Sensor Step Limit",
        SENSOR_STEP_LIMIT,
        "Illustrative usage-based wear"
    ])

    model.append([
        "Warning Threshold",
        WARNING_THRESHOLD,
        "Inspection recommended"
    ])

    model.append([
        "Service Threshold",
        SERVICE_THRESHOLD,
        "Maintenance required"
    ])

    model.append([
        "Motor Health Weight",
        40,
        "Percentage"
    ])

    model.append([
        "Battery Health Weight",
        35,
        "Percentage"
    ])

    model.append([
        "Sensor Health Weight",
        25,
        "Percentage"
    ])

    model.append([
        "Motor Fault Penalty",
        MOTOR_FAULT_PENALTY,
        "Health points per detected motor fault"
    ])

    model.append([
        "Sensor Fault Penalty",
        SENSOR_FAULT_PENALTY,
        "Health points per detected sensor fault"
    ])

    model.append([
        "Maintenance Priority",
        "Weakest component",
        "Prevents averages masking poor health"
    ])

    model.append([
        "Remaining Life Estimate",
        "Linear projection",
        "Time before simulated service threshold"
    ])

    model.append([
        "Data Scope",
        "Completed missions only",
        "Keep all original mission logs"
    ])

    model.append([
        "Validation",
        "Educational simulation",
        "Not a validated hardware failure model"
    ])

    # ======================================
    # FORMAT WORKBOOK
    # ======================================

    for sheet in workbook.worksheets:
        format_sheet(sheet)

    # ======================================
    # COMPONENT HEALTH CHART
    # ======================================

    chart = BarChart()

    chart.type = "col"
    chart.style = 10

    chart.title = "Robot Component Health"
    chart.y_axis.title = "Health (%)"

    chart.y_axis.scaling.min = 0
    chart.y_axis.scaling.max = 100

    chart.width = 25
    chart.height = 13

    data = Reference(
        dashboard,
        min_col=3,
        max_col=5,
        min_row=1,
        max_row=dashboard.max_row
    )

    categories = Reference(
        dashboard,
        min_col=1,
        min_row=2,
        max_row=dashboard.max_row
    )

    chart.add_data(
        data,
        titles_from_data=True
    )

    chart.set_categories(categories)

    colours = [
        "2563EB",
        "16A34A",
        "F59E0B"
    ]

    for series, colour in zip(
        chart.series,
        colours
    ):

        series.graphicalProperties.solidFill = colour

    dashboard.add_chart(chart, "A7")

    try:

        workbook.save(REPORT_FILE)

    except PermissionError:

        print(
            "\nClose the Excel report and try again."
        )

        return

    print("\nExcel maintenance report saved:")
    print(REPORT_FILE)


# ==========================================
# TERMINAL DASHBOARD
# ==========================================

def display_dashboard(assessments):

    print("\n" + "=" * 60)

    print("AUTOROUTE FLEET PRO")
    print("PREDICTIVE MAINTENANCE SYSTEM")

    print(f"Version: {VERSION}")

    print("=" * 60)

    for result in assessments:

        health = result["health"]
        usage = result["usage"]

        remaining = result[
            "remaining_missions"
        ]

        if remaining is None:
            remaining = "N/A"

        print(f"\nRobot: {result['robot_id']}")

        print("-" * 45)

        print(
            f"Overall Health: "
            f"{health['overall']}%"
        )

        print(
            f"Motor Health: "
            f"{health['motor']}%"
        )

        print(
            f"Battery Health: "
            f"{health['battery']}%"
        )

        print(
            f"Sensor Health: "
            f"{health['sensor']}%"
        )

        print(
            f"Maintenance Risk: "
            f"{result['risk']}"
        )

        print(
            f"Status: "
            f"{result['status']}"
        )

        print(
            f"Weakest Component: "
            f"{result['weakest_component']}"
        )

        print(
            f"Movements Since Service: "
            f"{int(usage['steps'])}"
        )

        print(
            f"Faults Since Service: "
            f"{int(usage['faults'])}"
        )

        print(
            f"Estimated Missions Before "
            f"Service: {remaining}"
        )

    print("\n" + "=" * 60)


# ==========================================
# MAIN PROGRAM
# ==========================================

def main():

    parser = argparse.ArgumentParser(
        description="AutoRoute Maintenance System"
    )

    parser.add_argument(
        "--service",
        metavar="ROBOT_ID",
        help="Record a full robot service"
    )

    args = parser.parse_args()

    try:

        missions = find_missions()

        if not missions:

            print("\nNo completed missions found.")
            print("Run fleet_faults.py first.")

            return

        robot_totals = collect_robot_data(
            missions
        )

        if not robot_totals:

            print("\nNo valid robot data found.")
            return

        history = load_history()

        if args.service:

            success = record_service(
                args.service,
                robot_totals,
                history
            )

            if not success:
                return

        assessments = []

        for robot_id in sorted(robot_totals):

            result = assess_robot(
                robot_id,
                robot_totals[robot_id],
                history
            )

            assessments.append(result)

        display_dashboard(assessments)

        generate_report(
            assessments,
            history
        )

    except (
        OSError,
        ValueError,
        KeyError
    ) as error:

        print(
            f"\nUnable to generate report: {error}"
        )


if __name__ == "__main__":

    main()
