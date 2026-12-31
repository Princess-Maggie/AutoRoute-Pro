
"""AutoRoute Pro v0.10.6 — Maintenance Controller."""

import argparse
import math

from datetime import datetime

import fleet_fault as fault_ui

from fleet_fault import FaultFleet

from fleet_pro import (
    a_star,
    energy,
    BATTERY_RESERVE,
    MAX_BATTERY,
    MOVE_INTERVAL
)

from predictive_maintenance import (
    find_missions,
    collect_robot_data,
    load_history,
    save_history,
    empty_totals,
    calculate_health,
    get_usage_since_service,
    SERVICE_THRESHOLD
)


# ==========================================
# SETTINGS
# ==========================================

VERSION = "0.10.6"

MAINTENANCE_BAYS = {
    "AMR-001": (0, 1),
    "AMR-002": (0, 13),
    "AMR-003": (19, 1)
}

SERVICE_TICKS = math.ceil(
    3 / MOVE_INTERVAL
)

SERVICE_COLOUR = (236, 148, 55)


# ==========================================
# MAINTENANCE FLEET CONTROLLER
# ==========================================

class MaintenanceFleet(FaultFleet):

    def __init__(self, demo=False):

        super().__init__()

        self.demo = demo

        self.historical = collect_robot_data(
            find_missions()
        )

        self.history = load_history()

        self.pending_history = []

        self.maintenance = {}

        self.service_counts = {
            r.robot_id: 0
            for r in self.robots
        }

        self.service_ticks = {
            r.robot_id: 0
            for r in self.robots
        }

        self.fault_counts = {}

        self.service_owner = None

        for r in self.robots:
            self.health(r)


    # ======================================
    # RESERVED MAINTENANCE BAYS
    # ======================================

    def restricted(self, r):

        return super().restricted(r) | {

            bay

            for rid, bay in
            MAINTENANCE_BAYS.items()

            if rid != r.robot_id

        }


    # ======================================
    # LIFETIME ROBOT STATISTICS
    # ======================================

    def lifetime(self, r):

        rid = r.robot_id

        totals = dict(

            self.historical.get(
                rid,
                empty_totals()
            )

        )

        totals["missions"] += 1
        totals["seconds"] += self.elapsed
        totals["steps"] += r.steps
        totals["energy"] += r.energy_used
        totals["charges"] += r.charging_sessions
        totals["deliveries"] += r.deliveries

        for key, value in (
            self.fault_counts.get(
                rid, {}
            ).items()
        ):

            totals[key] += value

        return totals


    # ======================================
    # LIVE COMPONENT HEALTH
    # ======================================

    def health(self, r):

        usage = get_usage_since_service(

            r.robot_id,

            self.lifetime(r),

            self.history +
            self.pending_history

        )

        return calculate_health(usage)


    # ======================================
    # FAULT MONITORING
    # ======================================

    def inject_fault(
        self,
        robot_id,
        fault_type
    ):

        if not super().inject_fault(
            robot_id,
            fault_type
        ):

            return False

        counts = self.fault_counts.setdefault(

            robot_id,

            {
                "faults": 0,
                "motor_faults": 0,
                "sensor_faults": 0
            }

        )

        counts["faults"] += 1

        if "motor" in fault_type.lower():

            counts["motor_faults"] += 1

        if "sensor" in fault_type.lower():

            counts["sensor_faults"] += 1

        return True


    # ======================================
    # REQUEST MAINTENANCE
    # ======================================

    def request_service(
        self,
        r,
        reason="Operator request"
    ):

        rid = r.robot_id

        if (
            rid in self.maintenance
            or r.status == "Docked"
        ):

            return False

        self.maintenance[rid] = {

            "stage": "requested",

            "requested_tick": self.tick,

            "remaining": SERVICE_TICKS,

            "reason": reason,

            "charge_started": False

        }

        self.log_event(
            rid,
            "MAINTENANCE_REQUESTED",
            reason
        )

        self.add_alert(
            f"{rid}: Service requested ({reason})"
        )

        return True


    # ======================================
    # AUTOMATIC MAINTENANCE SCHEDULING
    # ======================================

    def schedule_if_due(self, r):

        rid = r.robot_id

        if (
            rid in self.maintenance
            or r.status == "Docked"
        ):

            return

        health = self.health(r)["weakest"]

        if health <= SERVICE_THRESHOLD:

            self.request_service(
                r,
                f"Health {health:.1f}%"
            )

        elif (
            self.demo
            and self.service_counts[rid] == 0
            and r.deliveries >= 1
        ):

            self.request_service(
                r,
                "Demo inspection interval"
            )


    # ======================================
    # RELEASE UNCOLLECTED INVENTORY
    # ======================================

    def release_uncollected(self, r):

        if (
            r.order is not None
            and r.cargo is None
        ):

            order = r.order

            order["status"] = "Pending"

            order["assigned"] = "-"

            r.order = None

            self.log_event(
                r.robot_id,
                "ORDER_RELEASED",
                f"{order['id']} released for maintenance"
            )

            self.add_alert(
                f"{order['id']}: returned to queue"
            )


    # ======================================
    # CLEAR ROBOT ROUTE
    # ======================================

    def clear_route(self, r):

        r.destination = None

        r.planned_route = []

        r.previous_path = None

        r.route_available = True


    # ======================================
    # MAINTENANCE PRIORITY QUEUE
    # ======================================

    def service_priority(self):

        ready = [

            r

            for r in self.robots

            if r.robot_id in self.maintenance

            and self.maintenance[
                r.robot_id
            ]["stage"] == "waiting"

            and r.robot_id not in self.faults

        ]

        if not ready:
            return None

        return min(

            ready,

            key=lambda r: (

                self.health(r)["weakest"],

                self.maintenance[
                    r.robot_id
                ]["requested_tick"],

                r.robot_id

            )

        ).robot_id


    # ======================================
    # CHARGING OPERATIONS
    # ======================================

    def charge_at_station(
        self,
        r,
        state
    ):

        if r.position != r.charger:

            r.status = (
                "Maintenance: charging trip"
            )

            self.move(
                r,
                r.charger
            )

            return False

        self.clear_route(r)

        r.status = "Maintenance: charging"

        if not state["charge_started"]:

            if r.battery < MAX_BATTERY:

                r.charging_sessions += 1

            state["charge_started"] = True

        r.battery = min(
            MAX_BATTERY,
            r.battery + 10
        )

        return r.battery == MAX_BATTERY


    # ======================================
    # AUTOMATED MAINTENANCE OPERATIONS
    # ======================================

    def handle_maintenance(
        self,
        r,
        final=False
    ):

        rid = r.robot_id

        if rid in self.faults:

            return True

        self.schedule_if_due(r)

        state = self.maintenance.get(rid)

        if state is None:

            return False

        # Finish collected deliveries first.

        if r.cargo is not None:

            return False

        self.release_uncollected(r)

        self.service_ticks[rid] += 1

        bay = MAINTENANCE_BAYS[rid]

        stage = state["stage"]


        # ==================================
        # CHECK AVAILABLE BATTERY
        # ==================================

        if stage == "requested":

            self.clear_route(r)

            required = (

                energy(
                    self.plan(
                        r,
                        r.position,
                        bay
                    )
                )

                + energy(
                    self.plan(
                        r,
                        bay,
                        r.charger
                    )
                )

                + BATTERY_RESERVE

            )

            state["stage"] = (

                "precharge"

                if required > r.battery

                else "travel"

            )

            stage = state["stage"]


        # ==================================
        # CHARGE BEFORE MAINTENANCE
        # ==================================

        if stage == "precharge":

            if self.charge_at_station(
                r,
                state
            ):

                state["stage"] = "travel"

                state["charge_started"] = False

            return True


        # ==================================
        # TRAVEL TO MAINTENANCE BAY
        # ==================================

        if stage == "travel":

            r.status = "Maintenance: travelling"

            reserve = (

                energy(
                    self.plan(
                        r,
                        bay,
                        r.charger
                    )
                )

                + BATTERY_RESERVE

            )

            if self.move(
                r,
                bay,
                reserve
            ):

                state["stage"] = "waiting"

                r.status = "Maintenance: queued"

                self.clear_route(r)

                self.log_event(
                    rid,
                    "MAINTENANCE_BAY_REACHED",
                    str(bay)
                )

            return True


        # ==================================
        # WAIT FOR SERVICE
        # ==================================

        if stage == "waiting":

            self.clear_route(r)

            r.status = "Maintenance: queued"

            if (

                self.service_owner is None

                and self.service_priority() == rid

            ):

                self.service_owner = rid

                state["stage"] = "servicing"

                self.log_event(
                    rid,
                    "MAINTENANCE_STARTED",
                    str(bay)
                )

                self.add_alert(
                    f"{rid}: Servicing started at {bay}"
                )

            return True


        # ==================================
        # SERVICE ROBOT
        # ==================================

        if stage == "servicing":

            self.clear_route(r)

            state["remaining"] -= 1

            remaining = (
                state["remaining"]
                * MOVE_INTERVAL
            )

            r.status = (
                f"Servicing: {remaining:.1f}s"
            )

            if state["remaining"] <= 0:

                self.service_owner = None

                self.service_counts[rid] += 1

                self.pending_history.append({

                    "timestamp": (
                        datetime.now().isoformat(
                            timespec="seconds"
                        )
                    ),

                    "robot_id": rid,

                    "service": (
                        "Automated full component service"
                    ),

                    "baseline": self.lifetime(r)

                })

                state["stage"] = "postcharge"

                state["charge_started"] = False

                self.log_event(
                    rid,
                    "MAINTENANCE_COMPLETED",
                    "Wear baseline reset"
                )

                self.add_alert(
                    f"{rid}: Service complete; recharging"
                )

            return True


        # ==================================
        # RECHARGE AFTER MAINTENANCE
        # ==================================

        if stage == "postcharge":

            if self.charge_at_station(
                r,
                state
            ):

                state["stage"] = "return"

                state["charge_started"] = False

            return True


        # ==================================
        # RETURN TO STATION
        # ==================================

        if stage == "return":

            r.status = "Maintenance: returning"

            if self.move(
                r,
                r.home
            ):

                self.clear_route(r)

                del self.maintenance[rid]

                r.status = (

                    "Docked"

                    if final

                    else "Available"

                )

                self.log_event(
                    rid,
                    "MAINTENANCE_RELEASED",
                    r.status
                )

                self.add_alert(
                    f"{rid}: Returned to {r.status.lower()}"
                )

            return True

        return False


    # ======================================
    # ROBOT UPDATE
    # ======================================

    def update_robot(self, r):

        if not self.handle_maintenance(r):

            super().update_robot(r)


    # ======================================
    # FINAL CHARGING
    # ======================================

    def charge_robot(
        self,
        r,
        final=False
    ):

        if final and self.handle_maintenance(
            r,
            final=True
        ):

            return

        super().charge_robot(
            r,
            final
        )


    # ======================================
    # REFRESH NAVIGATION ROUTES
    # ======================================

    def refresh_routes(self):

        super().refresh_routes()

        for r in self.robots:

            rid = r.robot_id

            state = self.maintenance.get(rid)

            if (

                state is None

                or rid in self.faults

                or r.cargo is not None

            ):

                continue

            stage = state["stage"]

            if stage == "travel":

                goal = MAINTENANCE_BAYS[rid]

            elif stage in (
                "precharge",
                "postcharge"
            ):

                goal = r.charger

            elif stage == "return":

                goal = r.home

            else:

                self.clear_route(r)

                continue

            route = a_star(

                r.position,

                goal,

                self.restricted(r)
                | self.occupied(r)

            )

            r.destination = goal

            r.planned_route = route or []

            r.route_available = (
                route is not None
            )


    # ======================================
    # SAVE MAINTENANCE HISTORY
    # ======================================

    def finish_logging(self):

        if (
            self.logger is None
            or self.summary_saved
        ):

            return

        self.log_event(

            "SYSTEM",

            "MAINTENANCE_SUMMARY",

            f"Services: "
            f"{sum(self.service_counts.values())}; "

            f"Maintenance robot-seconds: "
            f"{sum(self.service_ticks.values()) * MOVE_INTERVAL:.2f}"

        )

        super().finish_logging()

        if (

            self.status == "Mission completed"

            and self.pending_history

        ):

            try:

                save_history(

                    self.history
                    + self.pending_history

                )

                self.history.extend(
                    self.pending_history
                )

                self.pending_history.clear()

            except (
                OSError,
                ValueError
            ) as error:

                self.add_alert(
                    f"Service history save failed: {error}"
                )


    # ======================================
    # MAINTENANCE PERFORMANCE REPORT
    # ======================================

    def report(self):

        super().report()

        print("\n--- Maintenance performance ---")

        for r in self.robots:

            rid = r.robot_id

            print(

                f"{rid}: "
                f"Health {self.health(r)['weakest']:.2f}% | "

                f"Services {self.service_counts[rid]} | "

                f"Maintenance time "
                f"{self.service_ticks[rid] * MOVE_INTERVAL:.2f}s"

            )


# ==========================================
# PYGAME CONTROL CENTRE
# ==========================================

def main(demo=False):

    original = fault_ui.FaultFleet

    fault_ui.FaultFleet = (

        lambda: MaintenanceFleet(demo=demo)

    )

    try:

        fault_ui.main()

    finally:

        fault_ui.FaultFleet = original


# ==========================================
# START PROGRAM
# ==========================================

if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--demo",
        action="store_true"
    )

    args = parser.parse_args()

    main(demo=args.demo)
