
import csv
from pathlib import Path
from datetime import datetime


class DataLogger:

    def __init__(self):

        self.mission_id = datetime.now().strftime(
            "%Y-%m-%d_%H-%M-%S_%f"
        )

        self.log_folder = (
            Path(__file__).resolve().parent
            / "mission_logs"
            / self.mission_id
        )

        self.log_folder.mkdir(
            parents=True,
            exist_ok=True
        )

        self.telemetry_file = (
            self.log_folder / "robot_telemetry.csv"
        )

        self.events_file = (
            self.log_folder / "mission_events.csv"
        )

        self.summary_file = (
            self.log_folder / "mission_summary.csv"
        )

        self.create_files()

        print("AutoRoute Data Logger Initialised")
        print(f"Mission ID: {self.mission_id}")
        print(f"Log folder: {self.log_folder}")

    # ======================================
    # CREATE CSV FILES
    # ======================================

    def create_files(self):

        self.write_row(
            self.telemetry_file,
            [
                "Timestamp",
                "Mission ID",
                "Robot ID",
                "Position X",
                "Position Y",
                "Battery Points",
                "Battery Percentage",
                "Status",
                "Cargo",
                "Steps",
                "Energy Used",
                "Deliveries",
                "Weight Transported",
                "Waits",
                "Reroutes",
                "Charging Sessions"
            ]
        )

        self.write_row(
            self.events_file,
            [
                "Timestamp",
                "Mission ID",
                "Robot ID",
                "Event",
                "Description"
            ]
        )

        self.write_row(
            self.summary_file,
            [
                "Mission ID",
                "Timestamp",
                "Mission Status",
                "Total Orders",
                "Completed Orders",
                "Completion Percentage",
                "Total Weight",
                "Total Movements",
                "Total Energy Used",
                "Total Charging Sessions",
                "Total Waits",
                "Total Reroutes",
                "Blocked Movements",
                "Robots Docked",
                "Mission Duration Seconds"
            ]
        )

    # ======================================
    # WRITE CSV ROW
    # ======================================

    def write_row(self, file_path, data):

        with open(
            file_path,
            "a",
            newline="",
            encoding="utf-8"
        ) as file:

            writer = csv.writer(file)
            writer.writerow(data)

    # ======================================
    # GENERATE TIMESTAMP
    # ======================================

    def timestamp(self):

        return datetime.now().isoformat(
            timespec="milliseconds"
        )

    # ======================================
    # LOG ROBOT TELEMETRY
    # ======================================

    def log_robot(self, robot):

        battery_percentage = round(
            robot.battery
            / robot.max_battery
            * 100,
            2
        )

        self.write_row(
            self.telemetry_file,
            [
                self.timestamp(),
                self.mission_id,
                robot.robot_id,
                robot.position[0],
                robot.position[1],
                robot.battery,
                battery_percentage,
                robot.status,
                robot.cargo or "Empty",
                robot.steps,
                robot.energy_used,
                robot.deliveries,
                robot.total_weight,
                robot.waits,
                robot.reroutes,
                robot.charging_sessions
            ]
        )

    # ======================================
    # LOG MISSION EVENTS
    # ======================================

    def log_event(
        self,
        robot_id,
        event,
        description
    ):

        self.write_row(
            self.events_file,
            [
                self.timestamp(),
                self.mission_id,
                robot_id,
                event,
                description
            ]
        )

    # ======================================
    # LOG FINAL MISSION SUMMARY
    # ======================================

    def log_summary(self, fleet):

        completed = fleet.completed()

        total_orders = len(fleet.orders)

        completion_percentage = round(
            completed / total_orders * 100,
            2
        ) if total_orders else 0

        robots_docked = sum(
            r.status == "Docked"
            and r.position == r.home
            for r in fleet.robots
        )

        self.write_row(
            self.summary_file,
            [
                self.mission_id,
                self.timestamp(),
                fleet.status,
                total_orders,
                completed,
                completion_percentage,
                sum(
                    r.total_weight
                    for r in fleet.robots
                ),
                sum(
                    r.steps
                    for r in fleet.robots
                ),
                sum(
                    r.energy_used
                    for r in fleet.robots
                ),
                sum(
                    r.charging_sessions
                    for r in fleet.robots
                ),
                sum(
                    r.waits
                    for r in fleet.robots
                ),
                sum(
                    r.reroutes
                    for r in fleet.robots
                ),
                fleet.blocked_movements,
                robots_docked,
                round(fleet.elapsed, 2)
            ]
        )

        print("Mission summary saved.")

    # ======================================
    # LOG ALL ROBOTS
    # ======================================

    def log_fleet(self, fleet):

        for robot in fleet.robots:

            self.log_robot(robot)


# ==========================================
# INDEPENDENT LOGGER TEST
# ==========================================

if __name__ == "__main__":

    logger = DataLogger()

    logger.log_event(
        "SYSTEM",
        "INITIALISATION",
        "Data logger successfully initialised"
    )

    logger.log_event(
        "AMR-001",
        "TEST",
        "Robot event logging test"
    )

    print("All CSV files created successfully.")
