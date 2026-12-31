
import pygame
import heapq

from data_logger import DataLogger
from excel_dashboard import generate_report


# ==========================================
# AUTOROUTE PRO V0.10.2
# ==========================================

WIDTH, HEIGHT = 20, 15

MAX_BATTERY = 160
ENERGY_PER_STEP = 2
BATTERY_RESERVE = 12
MAX_PAYLOAD = 10

MOVE_INTERVAL = 0.12
SPEED_OPTIONS = [0.5, 1, 2, 5, 10]

CHARGERS = {
    "AMR-001": (1, 0),
    "AMR-002": (1, 14),
    "AMR-003": (18, 0)
}

OBSTACLES = {
    (x, y)
    for x in [3, 6, 9, 12, 15, 18]
    for y in [2, 3, 4, 6, 7, 8, 10, 11, 12]
}

PICKUPS = [
    (x, y)
    for y in [1, 5, 9]
    for x in [1, 4, 7, 10, 13]
]

DELIVERIES = [
    (x, y)
    for y in [5, 9, 13]
    for x in [19, 18, 17, 16, 15]
]

WEIGHTS = [
    5, 8, 3, 6, 4,
    9, 2, 7, 10, 5,
    6, 4, 8, 3, 7
]

# ==========================================
# DYNAMIC ORDER ARRIVALS
# ==========================================

# Tick, pickup, delivery, weight, priority

ARRIVALS = [
    (25, (2, 1), (14, 13), 6, "Urgent"),
    (50, (5, 5), (13, 13), 8, "High"),
    (75, (8, 9), (12, 13), 4, "Normal"),
    (100, (11, 1), (11, 13), 7, "Urgent"),
    (125, (14, 5), (10, 13), 5, "High"),
    (150, (16, 1), (9, 13), 3, "Urgent")
]

TOTAL_ORDERS = len(WEIGHTS) + len(ARRIVALS)

PRIORITY = {
    "Urgent": 0,
    "High": 1,
    "Normal": 2
}

# ==========================================
# COLOURS
# ==========================================

BACKGROUND = (15, 23, 42)
PANEL = (30, 41, 59)
GRID = (51, 65, 85)

WHITE = (241, 245, 249)
GREY = (148, 163, 184)
RACK = (100, 116, 139)

BLUE = (59, 130, 246)
ORANGE = (249, 115, 22)
CYAN = (6, 182, 212)

GREEN = (34, 197, 94)
YELLOW = (234, 179, 8)
PURPLE = (168, 85, 247)
RED = (239, 68, 68)

PRIORITY_COLOURS = {
    "Urgent": RED,
    "High": ORANGE,
    "Normal": GREY
}


# ==========================================
# A* PATHFINDING
# ==========================================

def a_star(start, goal, restricted=()):

    blocked = OBSTACLES | set(restricted)

    if goal in blocked:
        return None

    def heuristic(p):

        return (
            abs(p[0] - goal[0])
            + abs(p[1] - goal[1])
        )

    queue = [(heuristic(start), 0, start)]

    costs = {start: 0}
    parents = {}

    while queue:

        _, cost, current = heapq.heappop(queue)

        if cost != costs[current]:
            continue

        if current == goal:

            path = [current]

            while current in parents:

                current = parents[current]
                path.append(current)

            return path[::-1]

        x, y = current

        neighbors = [
            (x + 1, y),
            (x - 1, y),
            (x, y + 1),
            (x, y - 1)
        ]

        for neighbor in neighbors:

            nx, ny = neighbor

            if not (
                0 <= nx < WIDTH
                and 0 <= ny < HEIGHT
            ):
                continue

            if neighbor in blocked:
                continue

            new_cost = cost + 1

            if new_cost < costs.get(
                neighbor, float("inf")
            ):

                costs[neighbor] = new_cost
                parents[neighbor] = current

                heapq.heappush(
                    queue,
                    (
                        new_cost + heuristic(neighbor),
                        new_cost,
                        neighbor
                    )
                )

    return None


def energy(path):

    if path is None:
        return float("inf")

    return (len(path) - 1) * ENERGY_PER_STEP


# ==========================================
# ROBOT CLASS
# ==========================================

class Robot:

    def __init__(self, robot_id, home, colour):

        self.robot_id = robot_id

        self.home = home
        self.position = home
        self.charger = CHARGERS[robot_id]
        self.colour = colour

        self.battery = MAX_BATTERY
        self.max_battery = MAX_BATTERY

        self.status = "Available"
        self.order = None
        self.cargo = None

        self.steps = 0
        self.energy_used = 0
        self.deliveries = 0
        self.total_weight = 0

        self.waits = 0
        self.reroutes = 0
        self.charging_sessions = 0

        self.previous_path = None

        self.planned_route = []
        self.destination = None
        self.movement_history = [home]
        self.route_available = True

    def remaining_distance(self):

        return max(
            0, len(self.planned_route) - 1
        )

    def remaining_energy(self):

        return (
            self.remaining_distance()
            * ENERGY_PER_STEP
        )


# ==========================================
# FLEET CONTROLLER
# ==========================================

class FleetController:

    def __init__(self):

        self.robots = [
            Robot("AMR-001", (0, 0), BLUE),
            Robot("AMR-002", (0, 14), ORANGE),
            Robot("AMR-003", (19, 0), CYAN)
        ]

        self.orders = [
            {
                "id": f"INV{i + 1:03d}",
                "pickup": p,
                "delivery": d,
                "weight": w,
                "status": "Pending",
                "assigned": "-",
                "priority": "Normal",
                "release": 0
            }

            for i, (p, d, w) in enumerate(
                zip(PICKUPS, DELIVERIES, WEIGHTS)
            )
        ]

        self.future_orders = list(ARRIVALS)

        self.status = "Awaiting mission"

        self.elapsed = 0
        self.real_elapsed = 0
        self.speed = 1

        self.tick = 0
        self.stalled = 0
        self.blocked_movements = 0

        self.logger = None
        self.summary_saved = False
        self.report_status = "Not generated"

    # ======================================
    # FLEET STATISTICS
    # ======================================

    def completed(self):

        return sum(
            o["status"] == "Delivered"
            for o in self.orders
        )

    def docked(self):

        return sum(
            r.status == "Docked"
            and r.position == r.home
            for r in self.robots
        )

    def throughput(self):

        if self.elapsed <= 0:
            return 0

        return self.completed() / self.elapsed * 60

    def pending_priority(self, priority):

        return sum(
            o["priority"] == priority
            and o["status"] == "Pending"
            for o in self.orders
        )

    def log_event(self, robot_id, event, description):

        if self.logger and not self.summary_saved:

            self.logger.log_event(
                robot_id,
                event,
                description
            )

    # ======================================
    # RELEASE NEW INVENTORY
    # ======================================

    def release_orders(self):

        while (
            self.future_orders
            and self.future_orders[0][0] <= self.tick
        ):

            tick, pickup, delivery, weight, priority = (
                self.future_orders.pop(0)
            )

            order = {
                "id": f"INV{len(self.orders) + 1:03d}",
                "pickup": pickup,
                "delivery": delivery,
                "weight": weight,
                "status": "Pending",
                "assigned": "-",
                "priority": priority,
                "release": tick
            }

            self.orders.append(order)

            print(
                f"NEW ORDER: {order['id']} | "
                f"{priority} | {weight} kg"
            )

            self.log_event(
                "SYSTEM",
                "ORDER_ARRIVED",
                f"{order['id']} | "
                f"Priority: {priority} | "
                f"Weight: {weight} kg | "
                f"Simulation time: {self.elapsed:.2f}s"
            )

    # ======================================
    # ROUTE PLANNING
    # ======================================

    def restricted(self, r):

        chargers = {
            other.charger
            for other in self.robots
            if other is not r
        }

        homes = {
            other.home
            for other in self.robots
            if other is not r
        }

        return chargers | homes

    def occupied(self, r):

        return {
            other.position
            for other in self.robots
            if other is not r
        }

    def plan(self, r, start, goal):

        return a_star(
            start,
            goal,
            self.restricted(r)
        )

    # ======================================
    # COLLISION-SAFE MOVEMENT
    # ======================================

    def move(self, r, goal, reserve=0):

        blocked = (
            self.restricted(r)
            | self.occupied(r)
        )

        path = a_star(
            r.position,
            goal,
            blocked
        )

        r.destination = goal
        r.planned_route = path or []
        r.route_available = path is not None

        if (
            path is None
            or energy(path) + reserve > r.battery
        ):

            r.waits += 1
            self.blocked_movements += 1

            return False

        if len(path) == 1:

            return True

        if (
            r.previous_path is not None
            and r.previous_path != path
        ):

            r.reroutes += 1

        r.position = path[1]

        r.previous_path = path[1:]
        r.planned_route = path[1:]

        r.movement_history.append(r.position)

        r.battery -= ENERGY_PER_STEP
        r.energy_used += ENERGY_PER_STEP
        r.steps += 1

        return r.position == goal

    # ======================================
    # PRIORITY TASK ALLOCATION
    # ======================================

    def assign(self, r):

        candidates = []

        for o in self.orders:

            if o["status"] != "Pending":
                continue

            if o["weight"] > MAX_PAYLOAD:
                continue

            pickup_path = self.plan(
                r, r.position, o["pickup"]
            )

            delivery_path = self.plan(
                r, o["pickup"], o["delivery"]
            )

            return_path = self.plan(
                r, o["delivery"], r.charger
            )

            required = (
                energy(pickup_path)
                + energy(delivery_path)
                + energy(return_path)
                + BATTERY_RESERVE
            )

            if required <= r.battery:

                candidates.append(
                    (
                        PRIORITY[o["priority"]],
                        len(pickup_path),
                        o["id"],
                        o
                    )
                )

        if candidates:

            # Priority first, distance second,
            # inventory ID third.
            o = min(
                candidates,
                key=lambda c: c[:3]
            )[3]

            r.order = o
            r.status = "Collecting"

            r.destination = o["pickup"]
            r.previous_path = None

            o["status"] = "Assigned"
            o["assigned"] = r.robot_id

            self.log_event(
                r.robot_id,
                "ORDER_ASSIGNED",
                f"Assigned {o['id']} | "
                f"Priority: {o['priority']}"
            )

        elif any(
            o["status"] == "Pending"
            for o in self.orders
        ):

            if r.battery < MAX_BATTERY - ENERGY_PER_STEP:

                r.status = "Going to charger"

            else:

                r.status = "Waiting"

        else:

            r.status = "Available"
            r.destination = None
            r.planned_route = []

    # ======================================
    # CHARGING AND DOCKING
    # ======================================

    def charge_robot(self, r, final=False):

        if r.status in (
            "Leaving charger",
            "Final docking"
        ):

            if self.move(r, r.home):

                r.status = (
                    "Docked" if final
                    else "Available"
                )

                r.previous_path = None
                r.planned_route = []
                r.destination = None

                if final:

                    print(
                        f"{r.robot_id}: Docked at {r.home}"
                    )

            return

        if r.position != r.charger:

            r.status = (
                "Returning to station"
                if final
                else "Going to charger"
            )

            self.move(r, r.charger)

            return

        if r.status not in (
            "Charging",
            "Final charging"
        ):

            r.charging_sessions += 1

        r.status = (
            "Final charging"
            if final
            else "Charging"
        )

        r.battery = min(
            MAX_BATTERY,
            r.battery + 10
        )

        if r.battery == MAX_BATTERY:

            r.status = (
                "Final docking"
                if final
                else "Leaving charger"
            )

            r.previous_path = None

    # ======================================
    # INDIVIDUAL ROBOT OPERATIONS
    # ======================================

    def update_robot(self, r):

        if r.status in (
            "Going to charger",
            "Charging",
            "Leaving charger"
        ):

            self.charge_robot(r)

            return

        if r.order is None:

            self.assign(r)

            return

        o = r.order

        reserve = (
            energy(
                self.plan(
                    r, o["delivery"], r.charger
                )
            )
            + BATTERY_RESERVE
        )

        # Collect inventory
        if r.cargo is None:

            reserve += energy(
                self.plan(
                    r, o["pickup"], o["delivery"]
                )
            )

            if self.move(
                r, o["pickup"], reserve
            ):

                r.cargo = o["id"]
                r.status = "Delivering"

                o["status"] = "In transit"

                r.previous_path = None

        # Deliver inventory
        elif self.move(
            r, o["delivery"], reserve
        ):

            o["status"] = "Delivered"
            o["completed_tick"] = self.tick

            r.deliveries += 1
            r.total_weight += o["weight"]

            r.order = None
            r.cargo = None

            r.previous_path = None
            r.status = "Available"

    # ======================================
    # LIVE ROUTE CALCULATIONS
    # ======================================

    def refresh_routes(self):

        for r in self.robots:

            if r.status in (
                "Available",
                "Waiting",
                "Charging",
                "Final charging",
                "Docked"
            ):

                r.planned_route = []
                r.destination = None
                r.route_available = True

                continue

            if r.status in (
                "Going to charger",
                "Returning to station"
            ):

                destination = r.charger

            elif r.status in (
                "Leaving charger",
                "Final docking"
            ):

                destination = r.home

            elif r.order is not None:

                destination = (
                    r.order["pickup"]
                    if r.cargo is None
                    else r.order["delivery"]
                )

            else:

                continue

            blocked = (
                self.restricted(r)
                | self.occupied(r)
            )

            path = a_star(
                r.position,
                destination,
                blocked
            )

            r.destination = destination
            r.route_available = path is not None
            r.planned_route = path or []

    # ======================================
    # SIMULATION SPEED
    # ======================================

    def set_speed(self, speed):

        if speed not in SPEED_OPTIONS:

            return

        if speed == self.speed:

            return

        previous_speed = self.speed

        self.speed = speed

        self.log_event(
            "SYSTEM",
            "SPEED_CHANGED",
            f"Speed changed from "
            f"{previous_speed:g}x to {speed:g}x"
        )

    # ======================================
    # CSV DATA LOGGING
    # ======================================

    def start_logging(self):

        self.logger = DataLogger()

        self.summary_saved = False
        self.report_status = "Awaiting completion"

        self.log_event(
            "SYSTEM",
            "MISSION_STARTED",
            f"Started with {len(self.robots)} robots, "
            f"{len(self.orders)} initial orders and "
            f"{len(self.future_orders)} scheduled arrivals"
        )

        self.logger.log_fleet(self)

    def capture_robot_state(self):

        return {
            r.robot_id: {
                "position": r.position,
                "battery": r.battery,
                "status": r.status,
                "cargo": r.cargo,
                "deliveries": r.deliveries,
                "charges": r.charging_sessions,
                "waits": r.waits,
                "reroutes": r.reroutes
            }

            for r in self.robots
        }

    def record_changes(self, previous):

        if self.logger is None:

            return

        for r in self.robots:

            old = previous[r.robot_id]

            if r.position != old["position"]:

                self.log_event(
                    r.robot_id,
                    "MOVEMENT",
                    f"{old['position']} to {r.position}"
                )

            if r.status != old["status"]:

                self.log_event(
                    r.robot_id,
                    "STATUS_CHANGE",
                    f"{old['status']} to {r.status}"
                )

            if (
                old["cargo"] is None
                and r.cargo is not None
            ):

                self.log_event(
                    r.robot_id,
                    "INVENTORY_COLLECTED",
                    f"Collected {r.cargo}"
                )

            if r.deliveries > old["deliveries"]:

                self.log_event(
                    r.robot_id,
                    "DELIVERY_COMPLETED",
                    f"Delivered {old['cargo']}"
                )

            if r.charging_sessions > old["charges"]:

                self.log_event(
                    r.robot_id,
                    "CHARGING_STARTED",
                    f"Charging at {r.charger}"
                )

            if (
                r.battery == MAX_BATTERY
                and (
                    old["battery"] < MAX_BATTERY
                    or r.charging_sessions > old["charges"]
                )
            ):

                self.log_event(
                    r.robot_id,
                    "CHARGING_COMPLETED",
                    "Battery reached 100%"
                )

            if r.waits > old["waits"]:

                self.log_event(
                    r.robot_id,
                    "MOVEMENT_DELAYED",
                    f"Delayed at {r.position}"
                )

            if r.reroutes > old["reroutes"]:

                self.log_event(
                    r.robot_id,
                    "ROUTE_RECALCULATED",
                    "Navigation route updated"
                )

            if (
                r.status == "Docked"
                and old["status"] != "Docked"
            ):

                self.log_event(
                    r.robot_id,
                    "ROBOT_DOCKED",
                    f"Docked at {r.home}"
                )

        self.logger.log_fleet(self)

    # ======================================
    # AUTOMATIC EXCEL REPORT
    # ======================================

    def finish_logging(self):

        if (
            self.logger is None
            or self.summary_saved
        ):

            return

        self.log_event(
            "SYSTEM",
            "MISSION_ENDED",
            f"Status: {self.status}; "
            f"Simulation time: {self.elapsed:.2f}s; "
            f"Execution time: {self.real_elapsed:.2f}s"
        )

        self.logger.log_summary(self)

        self.summary_saved = True

        print(
            f"\nMission data saved to:\n"
            f"{self.logger.log_folder}"
        )

        if self.status == "Mission completed":

            self.report_status = "Generating report"

            try:

                generate_report()

                self.report_status = "Report generated"

            except Exception as error:

                self.report_status = "Report failed"

                print(f"Excel report error: {error}")

        else:

            self.report_status = "Not required"

    # ======================================
    # TERMINAL PERFORMANCE REPORT
    # ======================================

    def report(self):

        print("\n================================")
        print("AUTOROUTE MISSION REPORT")
        print("================================")

        print(f"Status: {self.status}")

        print(
            f"Deliveries: "
            f"{self.completed()}/{TOTAL_ORDERS}"
        )

        print(f"Robots docked: {self.docked()}/3")

        print(
            f"Weight transported: "
            f"{sum(r.total_weight for r in self.robots)} kg"
        )

        print(
            f"Movements: "
            f"{sum(r.steps for r in self.robots)}"
        )

        print(
            f"Energy used: "
            f"{sum(r.energy_used for r in self.robots)} pts"
        )

        print(
            f"Charging sessions: "
            f"{sum(r.charging_sessions for r in self.robots)}"
        )

        print(f"Simulation time: {self.elapsed:.2f}s")

        print(
            f"Execution time: {self.real_elapsed:.2f}s"
        )

        print(
            f"Throughput: {self.throughput():.2f} orders/min"
        )

        print("\n--- Priority Performance ---")

        for priority in PRIORITY:

            orders = [
                o for o in self.orders
                if o["priority"] == priority
            ]

            completed = sum(
                o["status"] == "Delivered"
                for o in orders
            )

            print(
                f"{priority}: "
                f"{completed}/{len(orders)} delivered"
            )

        print("\n--- Individual Robot Performance ---")

        for r in self.robots:

            print(f"\nRobot: {r.robot_id}")
            print(f"Status: {r.status}")
            print(f"Position: {r.position}")

            print(
                f"Battery: "
                f"{r.battery / MAX_BATTERY * 100:.2f}%"
            )

            print(f"Deliveries: {r.deliveries}")
            print(f"Movements: {r.steps}")
            print(f"Waits: {r.waits}")
            print(f"Reroutes: {r.reroutes}")

    # ======================================
    # UPDATE FLEET
    # ======================================

    def update(self):

        previous = self.capture_robot_state()

        self.tick += 1

        self.elapsed = self.tick * MOVE_INTERVAL

        # Release scheduled inventory
        self.release_orders()

        before = [
            (
                r.position,
                r.battery,
                r.status,
                r.deliveries
            )

            for r in self.robots
        ]

        # Do not dock until all scheduled and
        # released orders have been delivered.
        final = (
            not self.future_orders
            and self.completed() == len(self.orders)
        )

        i = self.tick % len(self.robots)

        ordered_robots = (
            self.robots[i:]
            + self.robots[:i]
        )

        if final:

            if self.status != "Final charging and docking":

                self.log_event(
                    "SYSTEM",
                    "ALL_DELIVERIES_COMPLETED",
                    "Beginning final charging and docking"
                )

            for r in ordered_robots:

                if r.status == "Docked":

                    continue

                if r.status == "Leaving charger":

                    r.status = "Final docking"

                self.charge_robot(r, final=True)

        else:

            for r in ordered_robots:

                self.update_robot(r)

        self.refresh_routes()

        after = [
            (
                r.position,
                r.battery,
                r.status,
                r.deliveries
            )

            for r in self.robots
        ]

        if before == after:

            self.stalled += 1

        else:

            self.stalled = 0

        if final and self.docked() == 3:

            self.status = "Mission completed"

        elif self.stalled >= 150 and not self.future_orders:

            self.status = "Traffic stalled"

        elif final:

            self.status = "Final charging and docking"

        else:

            self.status = "Fleet operational"

        self.record_changes(previous)

        if self.status in (
            "Mission completed",
            "Traffic stalled"
        ):

            self.report()
            self.finish_logging()


# ==========================================
# GRAPHICAL CONTROL CENTRE
# ==========================================

def main():

    pygame.init()

    CANVAS_WIDTH = 1600
    CANVAS_HEIGHT = 950

    display = pygame.display.Info()

    window = pygame.display.set_mode(
        (
            min(1600, display.current_w - 40),
            min(950, display.current_h - 80)
        ),

        pygame.RESIZABLE
    )

    screen = pygame.Surface(
        (CANVAS_WIDTH, CANVAS_HEIGHT)
    )

    pygame.display.set_caption(
        "AutoRoute Pro v0.10.2 | Priority Fleet Control"
    )

    clock = pygame.time.Clock()

    fonts = {
        n: pygame.font.SysFont(
            "Arial", n, bold=n >= 21
        )

        for n in (12, 14, 16, 18, 21, 28)
    }

    fleet = FleetController()

    running = True
    active = False
    paused = False

    show_routes = True
    show_trails = False

    accumulator = 0
    offset = 0

    CELL = 44
    GRID_X = 20
    GRID_Y = 135

    DASH_X = 920
    DASH_WIDTH = 660

    buttons = [
        pygame.Rect(20, 890, 145, 42),
        pygame.Rect(175, 890, 120, 42),
        pygame.Rect(305, 890, 110, 42),
        pygame.Rect(425, 890, 175, 42),
        pygame.Rect(610, 890, 175, 42)
    ]

    speed_buttons = [
        pygame.Rect(
            1100 + i * 96,
            890,
            85,
            42
        )

        for i in range(len(SPEED_OPTIONS))
    ]

    # ======================================
    # DRAWING UTILITIES
    # ======================================

    def text(value, x, y, colour=WHITE, size=16):

        surface = fonts[size].render(
            str(value), True, colour
        )

        screen.blit(surface, (x, y))

    def panel(x, y, w, h, colour=PANEL):

        if w > 0 and h > 0:

            pygame.draw.rect(
                screen,
                colour,
                (x, y, w, h),
                border_radius=6
            )

    def button(rect, label, colour):

        pygame.draw.rect(
            screen,
            colour,
            rect,
            border_radius=6
        )

        surface = fonts[16].render(
            label, True, WHITE
        )

        screen.blit(
            surface,
            surface.get_rect(center=rect.center)
        )

    def center(position):

        return (
            GRID_X + position[0] * CELL + CELL // 2,
            GRID_Y + position[1] * CELL + CELL // 2
        )

    def draw_cell(position, colour, label=""):

        x, y = position

        rect = pygame.Rect(
            GRID_X + x * CELL,
            GRID_Y + y * CELL,
            CELL - 2,
            CELL - 2
        )

        pygame.draw.rect(
            screen,
            colour,
            rect,
            border_radius=4
        )

        if label:

            surface = fonts[14].render(
                label, True, WHITE
            )

            screen.blit(
                surface,
                surface.get_rect(center=rect.center)
            )

    # ======================================
    # LIVE ROUTE VISUALISATION
    # ======================================

    def draw_routes():

        for r in fleet.robots:

            if (
                show_trails
                and len(r.movement_history) > 1
            ):

                trail_colour = tuple(
                    int(c * 0.45)
                    for c in r.colour
                )

                points = [
                    center(p)
                    for p in r.movement_history
                ]

                pygame.draw.lines(
                    screen,
                    trail_colour,
                    False,
                    points,
                    2
                )

            if (
                show_routes
                and len(r.planned_route) > 1
            ):

                points = [
                    center(p)
                    for p in r.planned_route
                ]

                pygame.draw.lines(
                    screen,
                    r.colour,
                    False,
                    points,
                    4
                )

                for point in points[1:]:

                    pygame.draw.circle(
                        screen,
                        r.colour,
                        point,
                        3
                    )

            if show_routes and r.destination is not None:

                pygame.draw.circle(
                    screen,
                    r.colour,
                    center(r.destination),
                    CELL // 2 - 3,
                    3
                )

    # ======================================
    # WAREHOUSE
    # ======================================

    def draw_warehouse():

        for y in range(HEIGHT):

            for x in range(WIDTH):

                draw_cell(
                    (x, y),
                    RACK if (x, y) in OBSTACLES
                    else PANEL
                )

        for i, o in enumerate(fleet.orders):

            if o["status"] in (
                "Pending", "Assigned"
            ):

                colour = {
                    "Urgent": RED,
                    "High": ORANGE,
                    "Normal": PURPLE
                }[o["priority"]]

                draw_cell(
                    o["pickup"],
                    colour,
                    f"P{i + 1}"
                )

            if o["status"] != "Delivered":

                draw_cell(
                    o["delivery"],
                    GREEN,
                    f"D{i + 1}"
                )

        for i, r in enumerate(fleet.robots):

            draw_cell(
                r.home,
                GRID,
                f"H{i + 1}"
            )

            draw_cell(
                r.charger,
                YELLOW,
                f"C{i + 1}"
            )

        draw_routes()

        for i, r in enumerate(fleet.robots):

            draw_cell(
                r.position,
                r.colour,
                f"R{i + 1}"
            )

        legend = [
            ("Normal", PURPLE),
            ("High", ORANGE),
            ("Urgent", RED),
            ("Delivery", GREEN),
            ("Charger", YELLOW),
            ("Dock", GRID),
            ("Rack", RACK)
        ]

        for i, (label, colour) in enumerate(legend):

            x = 20 + i * 120

            panel(x, 810, 12, 12, colour)

            text(label, x + 20, 806, GREY, 14)

    # ======================================
    # KEY PERFORMANCE INDICATORS
    # ======================================

    def draw_kpis():

        completed = fleet.completed()

        kpis = [
            ("Fleet size", "3 robots"),

            (
                "Orders completed",
                f"{completed}/{TOTAL_ORDERS}"
            ),

            (
                "Orders released",
                f"{len(fleet.orders)}/{TOTAL_ORDERS}"
            ),

            (
                "Upcoming orders",
                len(fleet.future_orders)
            ),

            (
                "Weight moved",
                f"{sum(r.total_weight for r in fleet.robots)} kg"
            ),

            (
                "Movements",
                sum(r.steps for r in fleet.robots)
            ),

            (
                "Docked",
                f"{fleet.docked()}/3"
            )
        ]

        for i, (label, value) in enumerate(kpis):

            x = 20 + i * 224

            panel(x, 60, 216, 60)

            text(label, x + 10, 65, GREY, 14)

            text(value, x + 10, 86, WHITE, 21)

    # ======================================
    # ROBOT DASHBOARDS
    # ======================================

    def draw_robot_panel(r, index):

        x = DASH_X
        y = 135 + index * 138
        w = DASH_WIDTH

        panel(x, y, w, 130)

        pygame.draw.circle(
            screen,
            r.colour,
            (x + 18, y + 18),
            6
        )

        text(
            r.robot_id,
            x + 32, y + 5,
            WHITE, 21
        )

        status_colour = (
            YELLOW
            if "charg" in r.status.lower()
            or r.status == "Returning to station"
            else GREEN
        )

        text(
            r.status,
            x + 340, y + 10,
            status_colour, 16
        )

        ratio = r.battery / MAX_BATTERY

        battery_colour = (
            GREEN if ratio > 0.5
            else YELLOW if ratio > 0.2
            else RED
        )

        panel(
            x + 15, y + 39,
            525, 13,
            GRID
        )

        panel(
            x + 15, y + 39,
            int(525 * ratio),
            13, battery_colour
        )

        text(
            f"{ratio * 100:.2f}%",
            x + 550, y + 33,
            WHITE, 16
        )

        priority = (
            r.order["priority"]
            if r.order else "-"
        )

        order_id = (
            r.order["id"]
            if r.order else "-"
        )

        text(
            f"Order: {order_id}  |  "
            f"Priority: {priority}  |  "
            f"Cargo: {r.cargo or 'Empty'}  |  "
            f"Charger: C{index + 1}",
            x + 15, y + 61,
            PRIORITY_COLOURS.get(priority, GREY),
            14
        )

        if not r.route_available:

            route_info = "Route temporarily blocked"

        elif r.destination is None:

            route_info = "No active destination"

        else:

            route_info = (
                f"Target: {r.destination}  |  "
                f"Remaining: {r.remaining_distance()} cells  |  "
                f"Energy: {r.remaining_energy()} pts"
            )

        text(
            route_info,
            x + 15, y + 83,
            r.colour, 14
        )

        text(
            f"Steps: {r.steps}  |  "
            f"Waits: {r.waits}  |  "
            f"Charges: {r.charging_sessions}  |  "
            f"Reroutes: {r.reroutes}  |  "
            f"Deliveries: {r.deliveries}",
            x + 15, y + 105,
            WHITE, 14
        )

    # ======================================
    # LIVE PRIORITY INVENTORY TABLE
    # ======================================

    def draw_inventory():

        nonlocal offset

        x = DASH_X
        y = 552
        w = DASH_WIDTH
        h = 290

        panel(x, y, w, h)

        text(
            "Live Priority Inventory",
            x + 15, y + 10,
            WHITE, 21
        )

        cols = [
            x + 15,
            x + 125,
            x + 220,
            x + 330,
            x + 475
        ]

        headers = [
            "Order",
            "Weight",
            "Priority",
            "Robot",
            "Status"
        ]

        for col, label in zip(cols, headers):

            text(label, col, y + 42, GREY, 14)

        # Show urgent pending orders first.
        status_order = {
            "In transit": 0,
            "Assigned": 1,
            "Pending": 2,
            "Delivered": 3
        }

        sorted_orders = sorted(
            fleet.orders,

            key=lambda o: (
                status_order[o["status"]],
                PRIORITY[o["priority"]],
                o["id"]
            )
        )

        visible_rows = 10

        offset = min(
            offset,
            max(
                0,
                len(sorted_orders) - visible_rows
            )
        )

        visible_orders = sorted_orders[
            offset:offset + visible_rows
        ]

        for i, o in enumerate(visible_orders):

            row_y = y + 64 + i * 21

            pygame.draw.line(
                screen,
                GRID,
                (x + 10, row_y - 2),
                (x + w - 10, row_y - 2)
            )

            values = [
                o["id"],
                f"{o['weight']} kg",
                o["priority"],
                o["assigned"],
                o["status"]
            ]

            for j, (col, value) in enumerate(
                zip(cols, values)
            ):

                colour = WHITE

                if j == 2:

                    colour = PRIORITY_COLOURS[value]

                if j == 4:

                    colour = {
                        "Delivered": GREEN,
                        "In transit": YELLOW,
                        "Assigned": BLUE,
                        "Pending": GREY
                    }.get(value, WHITE)

                text(
                    value,
                    col,
                    row_y,
                    colour,
                    14
                )

    # ======================================
    # MAIN APPLICATION LOOP
    # ======================================

    while running:

        dt = clock.tick(60) / 1000

        if active and not paused:

            fleet.real_elapsed += dt

            accumulator += dt * fleet.speed

        for event in pygame.event.get():

            if event.type == pygame.QUIT:

                if active:

                    fleet.status = "Mission aborted"
                    fleet.finish_logging()

                running = False

                break

            elif event.type == pygame.VIDEORESIZE:

                window = pygame.display.set_mode(
                    (
                        max(950, event.w),
                        max(600, event.h)
                    ),

                    pygame.RESIZABLE
                )

            elif event.type == pygame.MOUSEWHEEL:

                offset = max(
                    0, offset - event.y
                )

            elif event.type == pygame.KEYDOWN:

                keys = {
                    pygame.K_1: 0.5,
                    pygame.K_2: 1,
                    pygame.K_3: 2,
                    pygame.K_4: 5,
                    pygame.K_5: 10
                }

                if event.key in keys:

                    fleet.set_speed(keys[event.key])

            elif (
                event.type == pygame.MOUSEBUTTONDOWN
                and event.button == 1
            ):

                current_w, current_h = window.get_size()

                mouse = (
                    int(
                        event.pos[0]
                        * CANVAS_WIDTH
                        / current_w
                    ),

                    int(
                        event.pos[1]
                        * CANVAS_HEIGHT
                        / current_h
                    )
                )

                # Start Fleet
                if (
                    buttons[0].collidepoint(mouse)
                    and fleet.status == "Awaiting mission"
                ):

                    fleet.status = "Fleet operational"

                    fleet.start_logging()

                    active = True
                    paused = False

                    accumulator = 0

                # Pause / Resume
                elif (
                    buttons[1].collidepoint(mouse)
                    and active
                ):

                    paused = not paused

                    fleet.log_event(
                        "SYSTEM",
                        "MISSION_PAUSED"
                        if paused
                        else "MISSION_RESUMED",
                        "User changed simulation state"
                    )

                # Reset
                elif buttons[2].collidepoint(mouse):

                    if active:

                        fleet.status = "Mission reset"
                        fleet.finish_logging()

                    previous_speed = fleet.speed

                    fleet = FleetController()

                    fleet.speed = previous_speed

                    active = False
                    paused = False

                    accumulator = 0
                    offset = 0

                # Toggle routes
                elif buttons[3].collidepoint(mouse):

                    show_routes = not show_routes

                # Toggle trails
                elif buttons[4].collidepoint(mouse):

                    show_trails = not show_trails

                # Select simulation speed
                else:

                    for rect, speed in zip(
                        speed_buttons,
                        SPEED_OPTIONS
                    ):

                        if rect.collidepoint(mouse):

                            fleet.set_speed(speed)

        if not running:

            break

        # ==================================
        # SIMULATION CLOCK
        # ==================================

        if active and not paused:

            updates_this_frame = 0

            while (
                accumulator >= MOVE_INTERVAL
                and updates_this_frame < 30
            ):

                accumulator -= MOVE_INTERVAL

                fleet.update()

                updates_this_frame += 1

                if fleet.status in (
                    "Mission completed",
                    "Traffic stalled"
                ):

                    active = False
                    accumulator = 0

                    break

        # ==================================
        # RENDER INTERFACE
        # ==================================

        screen.fill(BACKGROUND)

        text(
            "AutoRoute Pro | Industrial Fleet Control Centre",
            20, 15,
            WHITE, 28
        )

        text(
            "v0.10.2",
            1470, 22,
            GREY, 16
        )

        draw_kpis()
        draw_warehouse()

        for i, r in enumerate(fleet.robots):

            draw_robot_panel(r, i)

        draw_inventory()

        # ==================================
        # LIVE PRIORITY QUEUE
        # ==================================

        priority_counts = [
            (
                "Urgent pending",
                fleet.pending_priority("Urgent"),
                RED
            ),

            (
                "High pending",
                fleet.pending_priority("High"),
                ORANGE
            ),

            (
                "Normal pending",
                fleet.pending_priority("Normal"),
                GREY
            )
        ]

        for i, (label, value, colour) in enumerate(
            priority_counts
        ):

            x = 20 + i * 220

            text(
                f"{label}: {value}",
                x, 833,
                colour, 16
            )

        # Next order arrival countdown
        if fleet.future_orders:

            next_tick = fleet.future_orders[0][0]

            arrival_time = max(
                0,
                (next_tick - fleet.tick)
                * MOVE_INTERVAL
            )

            text(
                f"Next order: {arrival_time:.1f}s",
                680, 833,
                WHITE, 14
            )

        else:

            text(
                "All orders released",
                680, 833,
                GREEN, 14
            )

        # ==================================
        # LOGGING AND REPORTING INDICATORS
        # ==================================

        if fleet.summary_saved:

            logging_status = "CSV data saved"
            logging_colour = GREEN

        elif active and paused:

            logging_status = "Logging paused"
            logging_colour = YELLOW

        elif active:

            logging_status = "Recording mission data"
            logging_colour = RED

        else:

            logging_status = "Data logger ready"
            logging_colour = GREY

        text(
            logging_status,
            DASH_X, 850,
            logging_colour, 14
        )

        report_colour = (
            GREEN
            if fleet.report_status == "Report generated"
            else RED
            if fleet.report_status == "Report failed"
            else GREY
        )

        text(
            f"Excel: {fleet.report_status}",
            DASH_X + 290, 850,
            report_colour, 14
        )

        # ==================================
        # MISSION PROGRESS BAR
        # ==================================

        panel(
            20, 872,
            1560, 8,
            GRID
        )

        panel(
            20, 872,

            int(
                1560
                * fleet.completed()
                / TOTAL_ORDERS
            ),

            8, GREEN
        )

        # ==================================
        # CONTROL BUTTONS
        # ==================================

        labels = [
            "Start Fleet",
            "Resume" if paused else "Pause",
            "Reset",
            "Routes: ON" if show_routes else "Routes: OFF",
            "Trails: ON" if show_trails else "Trails: OFF"
        ]

        colours = [
            BLUE if fleet.status == "Awaiting mission"
            else RACK,

            GRID,
            GRID,

            BLUE if show_routes else GRID,

            BLUE if show_trails else GRID
        ]

        for rect, label, colour in zip(
            buttons, labels, colours
        ):

            button(rect, label, colour)

        # Speed controls
        for rect, speed in zip(
            speed_buttons,
            SPEED_OPTIONS
        ):

            colour = (
                BLUE
                if fleet.speed == speed
                else GRID
            )

            button(
                rect,
                f"{speed:g}x",
                colour
            )

        status = (
            "Paused"
            if paused
            else fleet.status
        )

        text(
            status,
            800, 890,
            RED
            if fleet.status == "Traffic stalled"
            else GREEN,
            14
        )

        text(
            f"Sim: {fleet.elapsed:.1f}s"
            f" | Real: {fleet.real_elapsed:.1f}s",
            800, 909,
            WHITE, 12
        )

        text(
            f"Throughput: {fleet.throughput():.2f} orders/min",
            1070, 15,
            GREEN, 16
        )

        text(
            f"Speed: {fleet.speed:g}x | "
            f"Energy: {sum(r.energy_used for r in fleet.robots)} pts",
            1070, 37,
            GREY, 14
        )

        scaled = pygame.transform.smoothscale(
            screen,
            window.get_size()
        )

        window.blit(scaled, (0, 0))

        pygame.display.flip()

    pygame.quit()


# ==========================================
# START APPLICATION
# ==========================================

if __name__ == "__main__":

    main()
