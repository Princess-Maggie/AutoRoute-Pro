
import csv
from pathlib import Path
from collections import Counter

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.chart import BarChart, Reference
from openpyxl.utils import get_column_letter


# ==========================================
# AUTOROUTE FLEET PRO
# FLEET ANALYTICS AND RELIABILITY
# ==========================================

VERSION = "0.10.4"

BASE_DIR = Path(__file__).resolve().parent
TICK_SECONDS = 0.12

DARK_BLUE = "14283F"
BLUE = "2563EB"
WHITE = "FFFFFF"
LIGHT_BLUE = "EAF2FF"


def read_csv(path):

    with open(
        path,
        "r",
        encoding="utf-8-sig",
        newline=""
    ) as file:

        return list(csv.DictReader(file))


def number(value):

    try:
        return float(value)
    except (ValueError, TypeError):
        return 0


def percentage(value, total):

    if total == 0:
        return None

    return round(value / total * 100, 2)


def divide(value, total):

    if total == 0:
        return None

    return round(value / total, 2)


# ==========================================
# FIND LATEST COMPLETED FAULT MISSION
# ==========================================

def find_latest_mission():

    missions = []

    for path in BASE_DIR.rglob(
        "mission_summary.csv"
    ):

        folder = path.parent

        telemetry_path = (
            folder / "robot_telemetry.csv"
        )

        events_path = (
            folder / "mission_events.csv"
        )

        if not telemetry_path.exists():
            continue

        if not events_path.exists():
            continue

        summaries = read_csv(path)

        if not summaries:
            continue

        summary = summaries[-1]

        if number(
            summary.get("Total Orders")
        ) <= 0:
            continue

        if number(
            summary.get("Completed Orders")
        ) != number(
            summary.get("Total Orders")
        ):
            continue

        if number(
            summary.get("Robots Docked")
        ) != 3:
            continue

        events = read_csv(events_path)

        if not any(
            row.get("Event") == "FAULT_SUMMARY"
            for row in events
        ):
            continue

        missions.append(
            (path.stat().st_mtime, folder)
        )

    if not missions:
        return None

    return max(missions)[1]


# ==========================================
# ROBOT STATUS CLASSIFICATION
# ==========================================

def classify_status(status):

    status = str(status).lower()
    status = status.replace("_", " ")
    status = status.replace("-", " ")

    if any(word in status for word in [
        "fault",
        "failure",
        "offline",
        "sensor error",
        "motor error"
    ]):
        return "Faulted"

    if "charg" in status:

        if any(word in status for word in [
            "return",
            "going",
            "moving",
            "to charger"
        ]):
            return "Returning"

        return "Charging"

    if any(word in status for word in [
        "collect",
        "deliver",
        "pickup",
        "pick up",
        "dropoff",
        "drop off"
    ]):
        return "Productive"

    if any(word in status for word in [
        "return",
        "homing"
    ]):
        return "Returning"

    if "dock" in status:
        return "Docked"

    if any(word in status for word in [
        "idle",
        "available",
        "standby"
    ]):
        return "Idle"

    if "wait" in status:
        return "Waiting"

    return "Other"


# ==========================================
# ANALYSE INDIVIDUAL ROBOTS
# ==========================================

def analyse_robot(robot_id, rows, duration):

    final = rows[-1]

    expected_ticks = round(
        duration / TICK_SECONDS
    )

    timing_valid = (
        expected_ticks > 0
        and len(rows) in (
            expected_ticks,
            expected_ticks + 1
        )
    )

    if len(rows) == expected_ticks + 1:
        samples = rows[1:]
    else:
        samples = rows

    counts = Counter()

    fault_lengths = []
    fault_start = None

    for index, row in enumerate(samples):

        status = classify_status(
            row.get("Status", "")
        )

        counts[status] += 1

        if status == "Faulted":

            if fault_start is None:
                fault_start = index

        elif fault_start is not None:

            fault_lengths.append(
                index - fault_start
            )

            fault_start = None

    total_ticks = len(samples)

    downtime = (
        counts["Faulted"] * TICK_SECONDS
        if timing_valid else None
    )

    availability = (
        percentage(
            total_ticks - counts["Faulted"],
            total_ticks
        )
        if timing_valid else None
    )

    utilisation = (
        percentage(
            counts["Productive"],
            total_ticks
        )
        if timing_valid else None
    )

    charging_time = (
        round(
            counts["Charging"] * TICK_SECONDS,
            2
        )
        if timing_valid else None
    )

    repair_times = [
        ticks * TICK_SECONDS
        for ticks in fault_lengths
    ] if timing_valid else []

    mttr = (
        round(
            sum(repair_times) /
            len(repair_times),
            2
        )
        if repair_times else None
    )

    deliveries = number(
        final.get("Deliveries")
    )

    energy = number(
        final.get("Energy Used")
    )

    return {
        "robot_id": robot_id,
        "deliveries": int(deliveries),
        "weight": number(
            final.get("Weight Transported")
        ),
        "steps": number(
            final.get("Steps")
        ),
        "energy": energy,
        "battery": number(
            final.get("Battery Percentage")
        ),
        "availability": availability,
        "utilisation": utilisation,
        "downtime": downtime,
        "mttr": mttr,
        "charging_time": charging_time,
        "charging_sessions": number(
            final.get("Charging Sessions")
        ),
        "waits": number(
            final.get("Waits")
        ),
        "reroutes": number(
            final.get("Reroutes")
        ),
        "energy_per_delivery": divide(
            energy,
            deliveries
        ),
        "repair_times": repair_times,
        "status_counts": counts,
        "timing_valid": timing_valid,
        "open_fault": fault_start is not None,
        "raw_statuses": Counter(
            row.get("Status", "Unknown")
            for row in rows
        )
    }


# ==========================================
# EXCEL FORMATTING
# ==========================================

def format_sheet(sheet):

    sheet.freeze_panes = "A2"
    sheet.sheet_view.showGridLines = False

    for cell in sheet[1]:

        cell.fill = PatternFill(
            fill_type="solid",
            fgColor=DARK_BLUE
        )

        cell.font = Font(
            bold=True,
            color=WHITE,
            size=11
        )

        cell.alignment = Alignment(
            horizontal="center",
            vertical="center",
            wrap_text=True
        )

    sheet.row_dimensions[1].height = 32

    for row in sheet.iter_rows(
        min_row=2
    ):

        for cell in row:

            cell.alignment = Alignment(
                vertical="center"
            )

            if cell.row % 2 == 0:

                cell.fill = PatternFill(
                    fill_type="solid",
                    fgColor=LIGHT_BLUE
                )

            if isinstance(cell.value, float):
                cell.number_format = "0.00"

    for column in sheet.columns:

        length = max(
            len(str(cell.value or ""))
            for cell in column
        )

        letter = get_column_letter(
            column[0].column
        )

        sheet.column_dimensions[
            letter
        ].width = min(
            max(length + 4, 15),
            75
        )


def add_chart(
    sheet,
    title,
    data_column,
    position,
    y_title
):

    chart = BarChart()

    chart.type = "col"
    chart.style = 10

    chart.title = title
    chart.y_axis.title = y_title
    chart.x_axis.title = "Robot"

    chart.height = 9
    chart.width = 17

    data = Reference(
        sheet,
        min_col=data_column,
        min_row=1,
        max_row=sheet.max_row
    )

    categories = Reference(
        sheet,
        min_col=1,
        min_row=2,
        max_row=sheet.max_row
    )

    chart.add_data(
        data,
        titles_from_data=True
    )

    chart.set_categories(categories)
    chart.legend = None

    chart.series[0].graphicalProperties.solidFill = BLUE

    sheet.add_chart(chart, position)


# ==========================================
# GENERATE ANALYTICS REPORT
# ==========================================

def generate_analytics():

    mission = find_latest_mission()

    if mission is None:

        print("\nNo completed fault mission found.")
        print("Run fleet_faults.py first.")
        print("Complete a mission and try again.")

        return

    telemetry = read_csv(
        mission / "robot_telemetry.csv"
    )

    events = read_csv(
        mission / "mission_events.csv"
    )

    summary = read_csv(
        mission / "mission_summary.csv"
    )[-1]

    duration = number(
        summary.get("Mission Duration Seconds")
    )

    mission_id = summary.get(
        "Mission ID",
        mission.name
    )

    robot_groups = {}

    for row in telemetry:

        robot_id = row.get("Robot ID")

        if robot_id:

            robot_groups.setdefault(
                robot_id,
                []
            ).append(row)

    if not robot_groups:

        print("No robot telemetry found.")
        return

    robots = []

    for robot_id in sorted(robot_groups):

        robots.append(
            analyse_robot(
                robot_id,
                robot_groups[robot_id],
                duration
            )
        )

    total_deliveries = sum(
        robot["deliveries"]
        for robot in robots
    )

    total_energy = sum(
        robot["energy"]
        for robot in robots
    )

    total_weight = sum(
        robot["weight"]
        for robot in robots
    )

    timing_valid = (
        len(robots) == 3
        and all(
            robot["timing_valid"]
            for robot in robots
        )
    )

    fleet_downtime = (
        sum(
            robot["downtime"]
            for robot in robots
        )
        if timing_valid else None
    )

    fleet_availability = (
        percentage(
            len(robots) * duration -
            fleet_downtime,
            len(robots) * duration
        )
        if timing_valid else None
    )

    fleet_utilisation = (
        round(
            sum(
                robot["utilisation"]
                for robot in robots
            ) / len(robots),
            2
        )
        if timing_valid else None
    )

    fleet_charging_time = (
        round(
            sum(
                robot["charging_time"]
                for robot in robots
            ),
            2
        )
        if timing_valid else None
    )

    repair_times = [
        repair
        for robot in robots
        for repair in robot["repair_times"]
    ]

    fleet_mttr = (
        divide(
            sum(repair_times),
            len(repair_times)
        )
        if timing_valid else None
    )

    event_counts = Counter(
        row.get("Event", "Unknown")
        for row in events
    )

    detected_faults = event_counts[
        "FAULT_DETECTED"
    ]

    recovered_faults = event_counts[
        "FAULT_RECOVERED"
    ]

    throughput = divide(
        total_deliveries,
        duration / 60
    )

    workbook = Workbook()

    # ======================================
    # SHEET 1: FLEET OVERVIEW
    # ======================================

    overview = workbook.active
    overview.title = "Fleet Overview"

    overview.append([
        "Performance Indicator",
        "Result",
        "Unit"
    ])

    overview_data = [

        ("Software Version", VERSION, ""),

        ("Mission ID", mission_id, ""),

        ("Robots", len(robots), "Robots"),

        (
            "Completed Deliveries",
            total_deliveries,
            "Orders"
        ),

        (
            "Order Completion",
            percentage(
                number(
                    summary.get("Completed Orders")
                ),
                number(
                    summary.get("Total Orders")
                )
            ),
            "%"
        ),

        (
            "Total Weight Transported",
            total_weight,
            "kg"
        ),

        (
            "Mission Duration",
            duration,
            "Simulated seconds"
        ),

        (
            "Fleet Availability",
            fleet_availability,
            "%"
        ),

        (
            "Productive Utilisation",
            fleet_utilisation,
            "%"
        ),

        (
            "Total Robot Downtime",
            fleet_downtime,
            "Robot-seconds"
        ),

        (
            "Mean Time to Repair",
            fleet_mttr,
            "Simulated seconds"
        ),

        (
            "Detected Faults",
            detected_faults,
            "Faults"
        ),

        (
            "Recovered Faults",
            recovered_faults,
            "Faults"
        ),

        (
            "Fault Recovery Rate",
            percentage(
                recovered_faults,
                detected_faults
            ),
            "%"
        ),

        (
            "Observed Repair Episodes",
            len(repair_times),
            "Episodes"
        ),

        (
            "Orders Released After Faults",
            event_counts["ORDER_RELEASED"],
            "Orders"
        ),

        (
            "Total Fleet Energy",
            total_energy,
            "Battery points"
        ),

        (
            "Energy Per Delivery",
            divide(
                total_energy,
                total_deliveries
            ),
            "Battery points"
        ),

        (
            "Delivery Throughput",
            throughput,
            "Orders per simulated minute"
        ),

        (
            "Total Charging Time",
            fleet_charging_time,
            "Robot-seconds"
        ),

        (
            "Charging Sessions",
            sum(
                robot["charging_sessions"]
                for robot in robots
            ),
            "Sessions"
        ),

        (
            "Total Robot Waits",
            sum(
                robot["waits"]
                for robot in robots
            ),
            "Waits"
        ),

        (
            "Total Reroutes",
            sum(
                robot["reroutes"]
                for robot in robots
            ),
            "Reroutes"
        ),

        (
            "Robots Safely Docked",
            number(
                summary.get("Robots Docked")
            ),
            "Robots"
        )

    ]

    for item in overview_data:

        overview.append([
            "N/A" if value is None else value
            for value in item
        ])

    # ======================================
    # SHEET 2: INDIVIDUAL ROBOT PERFORMANCE
    # ======================================

    performance = workbook.create_sheet(
        "Robot Performance"
    )

    performance.append([
        "Robot",
        "Deliveries",
        "Weight (kg)",
        "Availability (%)",
        "Utilisation (%)",
        "Downtime (s)",
        "MTTR (s)",
        "Energy Used",
        "Energy Per Delivery",
        "Charging Time (s)",
        "Charging Sessions",
        "Movements",
        "Waits",
        "Reroutes",
        "Final Battery (%)",
        "Workload Share (%)"
    ])

    for robot in robots:

        performance.append([
            robot["robot_id"],
            robot["deliveries"],
            robot["weight"],
            robot["availability"],
            robot["utilisation"],
            robot["downtime"],
            robot["mttr"],
            robot["energy"],
            robot["energy_per_delivery"],
            robot["charging_time"],
            robot["charging_sessions"],
            robot["steps"],
            robot["waits"],
            robot["reroutes"],
            robot["battery"],
            percentage(
                robot["deliveries"],
                total_deliveries
            )
        ])

    # ======================================
    # SHEET 3: ROBOT STATUS ANALYSIS
    # ======================================

    status_sheet = workbook.create_sheet(
        "Status Analysis"
    )

    status_sheet.append([
        "Robot",
        "Status",
        "Time (seconds)",
        "Percentage of Samples"
    ])

    for robot in robots:

        counts = robot["status_counts"]
        total = sum(counts.values())

        for status, count in sorted(
            counts.items()
        ):

            elapsed = (
                round(
                    count * TICK_SECONDS,
                    2
                )
                if robot["timing_valid"]
                else None
            )

            status_sheet.append([
                robot["robot_id"],
                status,
                elapsed,
                percentage(count, total)
            ])

    # ======================================
    # SHEET 4: FAULT AND RECOVERY LOG
    # ======================================

    fault_sheet = workbook.create_sheet(
        "Fault Log"
    )

    fault_sheet.append([
        "Timestamp",
        "Robot",
        "Event",
        "Description"
    ])

    for event in events:

        event_name = event.get(
            "Event",
            ""
        )

        if any(
            word in event_name.upper()
            for word in [
                "FAULT",
                "RECOVERY",
                "EMERGENCY",
                "ORDER_RELEASED"
            ]
        ):

            fault_sheet.append([
                event.get("Timestamp"),
                event.get("Robot ID"),
                event_name,
                event.get("Description")
            ])

    # ======================================
    # SHEET 5: DATA VALIDATION
    # ======================================

    validation = workbook.create_sheet(
        "Data Validation"
    )

    validation.append([
        "Check",
        "Result"
    ])

    validation.append([
        "Telemetry timing",
        "PASS" if timing_valid else
        "WARNING: Sample count mismatch"
    ])

    validation.append([
        "Expected robots",
        "PASS" if len(robots) == 3 else
        "WARNING"
    ])

    validation.append([
        "Delivery reconciliation",
        "PASS" if total_deliveries ==
        number(summary.get("Completed Orders"))
        else "WARNING"
    ])

    validation.append([
        "Fault recovery observations",
        "PASS" if len(repair_times) ==
        recovered_faults else
        "WARNING: Event and sample counts differ"
    ])

    validation.append([
        "Tick duration",
        TICK_SECONDS
    ])

    validation.append([
        "Availability definition",
        "Simulated time not recorded as faulted"
    ])

    validation.append([
        "Utilisation definition",
        "Time recorded collecting or delivering"
    ])

    validation.append([
        "MTTR definition",
        "Average observed completed fault duration"
    ])

    validation.append([
        "Timing limitation",
        "Faults between samples may be missed"
    ])

    validation.append([
        "Emergency stop limitation",
        "Paused simulation time is not measured"
    ])

    validation.append([
        "Energy measurement",
        "Simulated battery points, not kWh"
    ])

    validation.append([
        "Application",
        "Educational warehouse simulation"
    ])

    for robot in robots:

        if not robot["timing_valid"]:

            validation.append([
                robot["robot_id"],
                "Timing metrics unavailable"
            ])

        if robot["open_fault"]:

            validation.append([
                robot["robot_id"],
                "Unfinished observed fault"
            ])

        for status, count in (
            robot["raw_statuses"].items()
        ):

            validation.append([
                robot["robot_id"] +
                " raw status: " + status,
                count
            ])

    # ======================================
    # APPLY WORKBOOK FORMATTING
    # ======================================

    for sheet in workbook.worksheets:
        format_sheet(sheet)

    # ======================================
    # CREATE PERFORMANCE CHARTS
    # ======================================

    add_chart(
        performance,
        "Deliveries by Robot",
        2,
        "A7",
        "Deliveries"
    )

    add_chart(
        performance,
        "Robot Availability",
        4,
        "H7",
        "Percentage"
    )

    add_chart(
        performance,
        "Robot Utilisation",
        5,
        "A25",
        "Percentage"
    )

    add_chart(
        performance,
        "Energy Consumption",
        8,
        "H25",
        "Battery Points"
    )

    add_chart(
        performance,
        "Robot Downtime",
        6,
        "A43",
        "Simulated Seconds"
    )

    add_chart(
        performance,
        "Charging Sessions",
        11,
        "H43",
        "Sessions"
    )

    # ======================================
    # SAVE REPORT
    # ======================================

    report_path = (
        mission /
        "AutoRoute_Reliability_Report.xlsx"
    )

    try:

        workbook.save(report_path)

    except PermissionError:

        print(
            "Close the Excel report and try again."
        )

        return

    # ======================================
    # TERMINAL PERFORMANCE SUMMARY
    # ======================================

    print("\n" + "=" * 55)
    print("AUTOROUTE FLEET PRO")
    print("RELIABILITY AND PERFORMANCE ANALYTICS")
    print("=" * 55)

    print(f"Version: {VERSION}")
    print(f"Mission: {mission_id}")
    print(f"Robots: {len(robots)}")
    print(f"Deliveries: {total_deliveries}")
    print(f"Weight transported: {total_weight} kg")
    print(f"Mission duration: {duration} s")
    print(f"Fleet availability: {fleet_availability}")
    print(f"Fleet utilisation: {fleet_utilisation}")
    print(f"Fleet downtime: {fleet_downtime} s")
    print(f"MTTR: {fleet_mttr} s")
    print(f"Detected faults: {detected_faults}")
    print(f"Recovered faults: {recovered_faults}")
    print(f"Total energy: {total_energy}")
    print(f"Throughput: {throughput} orders/min")

    if not timing_valid:

        print(
            "\nWARNING: Telemetry timing mismatch."
        )

        print(
            "Check the Data Validation worksheet."
        )

    print("\nExcel report successfully generated.")
    print(f"Saved to: {report_path}")

    print("=" * 55)


# ==========================================
# START PROGRAM
# ==========================================

if __name__ == "__main__":

    generate_analytics()
