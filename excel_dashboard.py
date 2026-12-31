
import pandas as pd

from pathlib import Path
from openpyxl import load_workbook
from openpyxl.styles import (
    Font,
    PatternFill,
    Alignment,
    Border,
    Side
)
from openpyxl.chart import (
    BarChart,
    LineChart,
    PieChart,
    Reference
)
from openpyxl.utils import get_column_letter
from openpyxl.formatting.rule import ColorScaleRule


# ==========================================
# AUTOROUTE EXCEL ENGINEERING DASHBOARD
# ==========================================

BASE_FOLDER = Path(__file__).resolve().parent
LOG_FOLDER = BASE_FOLDER / "mission_logs"
REPORT_FOLDER = BASE_FOLDER / "engineering_reports"

REPORT_FOLDER.mkdir(
    parents=True,
    exist_ok=True
)

NAVY = "0F172A"
BLUE = "2563EB"
WHITE = "FFFFFF"
GREEN = "16A34A"
GREY = "64748B"
LIGHT = "F1F5F9"
ORANGE = "EA580C"
RED = "DC2626"


# ==========================================
# FIND LATEST COMPLETED MISSION
# ==========================================

def find_latest_mission():

    if not LOG_FOLDER.exists():

        raise FileNotFoundError(
            "Mission logs folder not found."
        )

    folders = sorted(
        [
            folder
            for folder in LOG_FOLDER.iterdir()
            if folder.is_dir()
        ],
        key=lambda folder: folder.name,
        reverse=True
    )

    for folder in folders:

        required_files = [
            folder / "robot_telemetry.csv",
            folder / "mission_events.csv",
            folder / "mission_summary.csv"
        ]

        if not all(
            file.exists()
            for file in required_files
        ):
            continue

        summary = pd.read_csv(
            folder / "mission_summary.csv"
        )

        if summary.empty:
            continue

        if (
            summary.iloc[-1]["Mission Status"]
            == "Mission completed"
        ):

            return folder

    raise FileNotFoundError(
        "No completed warehouse mission found. "
        "Run AutoRoute Pro and complete a mission."
    )


# ==========================================
# LOAD MISSION DATA
# ==========================================

def load_data(folder):

    telemetry = pd.read_csv(
        folder / "robot_telemetry.csv"
    )

    events = pd.read_csv(
        folder / "mission_events.csv"
    )

    summary = pd.read_csv(
        folder / "mission_summary.csv"
    )

    telemetry["Timestamp"] = pd.to_datetime(
        telemetry["Timestamp"]
    )

    telemetry = telemetry.sort_values(
        "Timestamp"
    )

    start_time = telemetry["Timestamp"].min()

    telemetry["Elapsed Seconds"] = (
        telemetry["Timestamp"] - start_time
    ).dt.total_seconds()

    return telemetry, events, summary


# ==========================================
# ROBOT PERFORMANCE ANALYSIS
# ==========================================

def robot_analysis(telemetry):

    final = (
        telemetry
        .groupby("Robot ID")
        .tail(1)
        .copy()
    )

    performance = final[
        [
            "Robot ID",
            "Status",
            "Battery Percentage",
            "Steps",
            "Energy Used",
            "Deliveries",
            "Weight Transported",
            "Waits",
            "Reroutes",
            "Charging Sessions"
        ]
    ].copy()

    performance["Energy per Delivery"] = (
        performance["Energy Used"]
        / performance["Deliveries"].replace(
            0, float("nan")
        )
    ).round(2)

    performance["Weight per Movement"] = (
        performance["Weight Transported"]
        / performance["Steps"].replace(
            0, float("nan")
        )
    ).round(3)

    performance["Delivery Share (%)"] = (
        performance["Deliveries"]
        / max(
            performance["Deliveries"].sum(),
            1
        )
        * 100
    ).round(2)

    return performance.sort_values(
        "Robot ID"
    )


# ==========================================
# BATTERY ANALYSIS
# ==========================================

def battery_analysis(telemetry):

    data = telemetry.copy()

    data["Second"] = (
        data["Elapsed Seconds"]
        .astype(int)
    )

    battery = data.pivot_table(
        index="Second",
        columns="Robot ID",
        values="Battery Percentage",
        aggfunc="last"
    )

    battery = (
        battery
        .sort_index()
        .ffill()
        .reset_index()
    )

    battery.columns.name = None

    return battery


# ==========================================
# INVENTORY ANALYSIS
# ==========================================

def inventory_analysis(events):

    deliveries = events[
        events["Event"]
        == "DELIVERY_COMPLETED"
    ].copy()

    deliveries["Inventory ID"] = (
        deliveries["Description"]
        .str.replace(
            "Delivered ",
            "",
            regex=False
        )
    )

    deliveries = deliveries[
        [
            "Timestamp",
            "Robot ID",
            "Inventory ID",
            "Description"
        ]
    ]

    return deliveries


# ==========================================
# TRAFFIC ANALYSIS
# ==========================================

def traffic_analysis(performance):

    traffic = performance[
        [
            "Robot ID",
            "Steps",
            "Waits",
            "Reroutes"
        ]
    ].copy()

    attempts = (
        traffic["Steps"]
        + traffic["Waits"]
    ).replace(0, float("nan"))

    traffic["Movement Success (%)"] = (
        traffic["Steps"]
        / attempts
        * 100
    ).round(2)

    traffic["Movement Delay (%)"] = (
        traffic["Waits"]
        / attempts
        * 100
    ).round(2)

    return traffic


# ==========================================
# ROBOT STATUS ANALYSIS
# ==========================================

def status_analysis(telemetry):

    status = pd.crosstab(
        telemetry["Robot ID"],
        telemetry["Status"]
    )

    status = status.reset_index()

    return status


# ==========================================
# FORMAT EXCEL WORKSHEETS
# ==========================================

def format_sheet(ws):

    ws.freeze_panes = "A2"

    ws.sheet_view.showGridLines = False

    if ws.max_row >= 1:

        ws.auto_filter.ref = ws.dimensions

    for cell in ws[1]:

        cell.fill = PatternFill(
            "solid",
            fgColor=NAVY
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

    ws.row_dimensions[1].height = 32

    for row in ws.iter_rows(min_row=2):

        for cell in row:

            cell.alignment = Alignment(
                vertical="center"
            )

            if cell.row % 2 == 0:

                cell.fill = PatternFill(
                    "solid",
                    fgColor=LIGHT
                )

            if isinstance(cell.value, float):

                cell.number_format = "0.00"

    for column in ws.columns:

        letter = get_column_letter(
            column[0].column
        )

        length = max(
            len(str(cell.value or ""))
            for cell in column
        )

        ws.column_dimensions[letter].width = (
            min(max(length + 4, 14), 45)
        )


# ==========================================
# CREATE KPI CARDS
# ==========================================

def kpi_card(
    ws,
    start_col,
    start_row,
    label,
    value,
    colour=BLUE
):

    end_col = start_col + 2

    ws.merge_cells(
        start_row=start_row,
        start_column=start_col,
        end_row=start_row,
        end_column=end_col
    )

    ws.merge_cells(
        start_row=start_row + 1,
        start_column=start_col,
        end_row=start_row + 2,
        end_column=end_col
    )

    label_cell = ws.cell(
        start_row,
        start_col
    )

    label_cell.value = label

    label_cell.font = Font(
        bold=True,
        color=WHITE,
        size=11
    )

    label_cell.fill = PatternFill(
        "solid",
        fgColor=NAVY
    )

    label_cell.alignment = Alignment(
        horizontal="center",
        vertical="center"
    )

    value_cell = ws.cell(
        start_row + 1,
        start_col
    )

    value_cell.value = value

    value_cell.font = Font(
        bold=True,
        color=colour,
        size=24
    )

    value_cell.fill = PatternFill(
        "solid",
        fgColor=LIGHT
    )

    value_cell.alignment = Alignment(
        horizontal="center",
        vertical="center"
    )


# ==========================================
# CREATE BAR CHART
# ==========================================

def create_bar_chart(
    source,
    title,
    data_column,
    category_column=1,
    y_title=""
):

    chart = BarChart()

    chart.type = "col"
    chart.style = 10

    chart.title = title

    chart.y_axis.title = y_title
    chart.x_axis.title = "Robot"

    data = Reference(
        source,
        min_col=data_column,
        min_row=1,
        max_row=source.max_row
    )

    categories = Reference(
        source,
        min_col=category_column,
        min_row=2,
        max_row=source.max_row
    )

    chart.add_data(
        data,
        titles_from_data=True
    )

    chart.set_categories(categories)

    chart.legend = None

    chart.width = 18
    chart.height = 9

    return chart


# ==========================================
# CREATE BATTERY CHART
# ==========================================

def create_battery_chart(ws):

    chart = LineChart()

    chart.title = "Robot Battery Performance"

    chart.style = 13

    chart.y_axis.title = "Battery (%)"
    chart.x_axis.title = "Elapsed Time (seconds)"

    chart.y_axis.scaling.min = 0
    chart.y_axis.scaling.max = 100

    data = Reference(
        ws,
        min_col=2,
        max_col=ws.max_column,
        min_row=1,
        max_row=ws.max_row
    )

    categories = Reference(
        ws,
        min_col=1,
        min_row=2,
        max_row=ws.max_row
    )

    chart.add_data(
        data,
        titles_from_data=True
    )

    chart.set_categories(categories)

    colours = [
        BLUE,
        ORANGE,
        GREEN
    ]

    for i, series in enumerate(chart.series):

        series.graphicalProperties.line.solidFill = (
            colours[i % len(colours)]
        )

        series.graphicalProperties.line.width = 25000

    chart.width = 34
    chart.height = 12

    return chart


# ==========================================
# CREATE DELIVERY PIE CHART
# ==========================================

def create_delivery_chart(ws):

    chart = PieChart()

    chart.title = "Delivery Distribution"

    labels = Reference(
        ws,
        min_col=1,
        min_row=2,
        max_row=ws.max_row
    )

    data = Reference(
        ws,
        min_col=6,
        min_row=1,
        max_row=ws.max_row
    )

    chart.add_data(
        data,
        titles_from_data=True
    )

    chart.set_categories(labels)

    chart.width = 18
    chart.height = 9

    return chart


# ==========================================
# BUILD MAIN DASHBOARD
# ==========================================

def build_dashboard(wb, summary):

    ws = wb.create_sheet(
        "Dashboard",
        0
    )

    ws.sheet_view.showGridLines = False

    for col in range(1, 17):

        ws.column_dimensions[
            get_column_letter(col)
        ].width = 11

    ws.merge_cells("A1:P2")

    ws["A1"] = (
        "AUTOROUTE PRO | "
        "ENGINEERING PERFORMANCE DASHBOARD"
    )

    ws["A1"].font = Font(
        size=22,
        bold=True,
        color=WHITE
    )

    ws["A1"].fill = PatternFill(
        "solid",
        fgColor=NAVY
    )

    ws["A1"].alignment = Alignment(
        horizontal="center",
        vertical="center"
    )

    ws.merge_cells("A3:P3")

    ws["A3"] = (
        f"Mission ID: {summary['Mission ID']}"
    )

    ws["A3"].font = Font(
        italic=True,
        color=GREY
    )

    ws["A3"].alignment = Alignment(
        horizontal="center"
    )

    # Primary mission KPIs

    kpi_card(
        ws, 1, 5,
        "Delivery Completion",
        f"{summary['Completion Percentage']:.0f}%",
        GREEN
    )

    kpi_card(
        ws, 5, 5,
        "Orders Delivered",
        f"{summary['Completed Orders']}/"
        f"{summary['Total Orders']}",
        GREEN
    )

    kpi_card(
        ws, 9, 5,
        "Weight Transported",
        f"{summary['Total Weight']} kg"
    )

    kpi_card(
        ws, 13, 5,
        "Robots Docked",
        f"{summary['Robots Docked']}/3",
        GREEN
    )

    # Secondary engineering KPIs

    kpi_card(
        ws, 1, 9,
        "Total Movements",
        int(summary["Total Movements"])
    )

    kpi_card(
        ws, 5, 9,
        "Energy Consumed",
        f"{summary['Total Energy Used']} pts"
    )

    kpi_card(
        ws, 9, 9,
        "Charging Sessions",
        int(summary["Total Charging Sessions"]),
        ORANGE
    )

    kpi_card(
        ws, 13, 9,
        "Mission Duration",
        f"{summary['Mission Duration Seconds']:.1f}s"
    )

    # Traffic performance KPIs

    kpi_card(
        ws, 1, 13,
        "Traffic Delays",
        int(summary["Total Waits"]),
        ORANGE
    )

    kpi_card(
        ws, 5, 13,
        "Route Recalculations",
        int(summary["Total Reroutes"])
    )

    kpi_card(
        ws, 9, 13,
        "Blocked Movements",
        int(summary["Blocked Movements"]),
        RED
    )

    duration = max(
        float(summary["Mission Duration Seconds"]),
        0.001
    )

    throughput = (
        summary["Completed Orders"]
        / duration
        * 60
    )

    kpi_card(
        ws, 13, 13,
        "Orders per Minute",
        round(throughput, 2)
    )

    # Dashboard charts

    battery_chart = create_battery_chart(
        wb["Battery Analysis"]
    )

    ws.add_chart(
        battery_chart,
        "A18"
    )

    delivery_chart = create_bar_chart(
        wb["Robot Performance"],
        "Deliveries per Robot",
        6,
        y_title="Orders"
    )

    ws.add_chart(
        delivery_chart,
        "A42"
    )

    energy_chart = create_bar_chart(
        wb["Robot Performance"],
        "Energy Consumption per Robot",
        5,
        y_title="Energy Points"
    )

    ws.add_chart(
        energy_chart,
        "I42"
    )

    traffic_chart = create_bar_chart(
        wb["Traffic Analysis"],
        "Traffic Delays per Robot",
        3,
        y_title="Wait Events"
    )

    ws.add_chart(
        traffic_chart,
        "A61"
    )

    pie_chart = create_delivery_chart(
        wb["Robot Performance"]
    )

    ws.add_chart(
        pie_chart,
        "I61"
    )

    ws.merge_cells("A80:P80")

    ws["A80"] = (
        "Automatically generated from "
        "AutoRoute Pro mission telemetry."
    )

    ws["A80"].font = Font(
        italic=True,
        color=GREY
    )


# ==========================================
# GENERATE COMPLETE EXCEL REPORT
# ==========================================

def generate_report():

    print("\n================================")
    print("AUTOROUTE ENGINEERING REPORT")
    print("================================")

    print("\nSearching for completed missions...")

    mission_folder = find_latest_mission()

    print(
        f"Mission found: "
        f"{mission_folder.name}"
    )

    telemetry, events, summary = load_data(
        mission_folder
    )

    print("Mission data loaded.")

    performance = robot_analysis(
        telemetry
    )

    battery = battery_analysis(
        telemetry
    )

    inventory = inventory_analysis(
        events
    )

    traffic = traffic_analysis(
        performance
    )

    statuses = status_analysis(
        telemetry
    )

    print("Engineering analysis completed.")

    report_path = (
        REPORT_FOLDER
        / f"AutoRoute_{mission_folder.name}.xlsx"
    )

    # Export all datasets

    with pd.ExcelWriter(
        report_path,
        engine="openpyxl"
    ) as writer:

        performance.to_excel(
            writer,
            sheet_name="Robot Performance",
            index=False
        )

        battery.to_excel(
            writer,
            sheet_name="Battery Analysis",
            index=False
        )

        inventory.to_excel(
            writer,
            sheet_name="Inventory Analysis",
            index=False
        )

        traffic.to_excel(
            writer,
            sheet_name="Traffic Analysis",
            index=False
        )

        statuses.to_excel(
            writer,
            sheet_name="Robot Status Analysis",
            index=False
        )

        events.to_excel(
            writer,
            sheet_name="Mission Events",
            index=False
        )

        telemetry.to_excel(
            writer,
            sheet_name="Raw Telemetry",
            index=False
        )

        summary.to_excel(
            writer,
            sheet_name="Mission Summary",
            index=False
        )

    print("Excel worksheets created.")

    # Load workbook for formatting

    wb = load_workbook(report_path)

    for ws in wb.worksheets:

        format_sheet(ws)

    # Battery heatmap

    battery_ws = wb["Battery Analysis"]

    if battery_ws.max_row >= 2:

        last_column = get_column_letter(
            battery_ws.max_column
        )

        battery_ws.conditional_formatting.add(
            f"B2:{last_column}{battery_ws.max_row}",
            ColorScaleRule(
                start_type="num",
                start_value=0,
                start_color="F87171",
                mid_type="num",
                mid_value=50,
                mid_color="FDE047",
                end_type="num",
                end_value=100,
                end_color="4ADE80"
            )
        )

    # Create main dashboard

    build_dashboard(
        wb,
        summary.iloc[-1]
    )

    wb.active = 0

    wb.save(report_path)

    print("\n================================")
    print("REPORT GENERATED SUCCESSFULLY")
    print("================================")

    print(
        f"Telemetry records: {len(telemetry)}"
    )

    print(
        f"Mission events: {len(events)}"
    )

    print(
        f"Completed deliveries: {len(inventory)}"
    )

    print(
        f"Worksheets: {len(wb.worksheets)}"
    )

    print(
        f"\nReport saved to:\n{report_path}"
    )


# ==========================================
# START REPORT GENERATOR
# ==========================================

if __name__ == "__main__":

    try:

        generate_report()

    except Exception as error:

        print(
            f"\nREPORT ERROR: {error}"
        )

        raise
