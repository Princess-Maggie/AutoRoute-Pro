
import pygame

from fleet_pro import (
    FleetController,
    WIDTH, HEIGHT,
    OBSTACLES,
    MAX_BATTERY,
    MOVE_INTERVAL,
    TOTAL_ORDERS,
    SPEED_OPTIONS,
    PRIORITY,
    BACKGROUND, PANEL, GRID,
    WHITE, GREY, RACK,
    BLUE, ORANGE, CYAN,
    GREEN, YELLOW, PURPLE, RED
)


# ==========================================
# AUTOROUTE PRO V0.10.3
# FAULT SIMULATION AND RECOVERY
# ==========================================

RECOVERY_SECONDS = 3

RECOVERY_TICKS = round(
    RECOVERY_SECONDS / MOVE_INTERVAL
)


class FaultFleet(FleetController):

    def __init__(self):

        super().__init__()

        self.faults = {}

        self.total_faults = 0
        self.recovered_faults = 0
        self.reassigned_orders = 0
        self.emergency_stops = 0

        self.alerts = []

    # ======================================
    # ALERT SYSTEM
    # ======================================

    def add_alert(self, message):

        entry = (
            f"{self.elapsed:.2f}s | {message}"
        )

        self.alerts.append(entry)

        self.alerts = self.alerts[-100:]

        print(entry)

    # ======================================
    # INJECT ROBOT FAULT
    # ======================================

    def inject_fault(self, robot_id, fault_type):

        robot = next(
            (
                r for r in self.robots
                if r.robot_id == robot_id
            ),
            None
        )

        if robot is None:
            return False

        if robot_id in self.faults:
            return False

        if robot.status == "Docked":
            return False

        previous_status = robot.status

        self.total_faults += 1

        # Release uncollected inventory so
        # another available robot can collect it.

        if (
            robot.order is not None
            and robot.cargo is None
        ):

            order = robot.order

            order["status"] = "Pending"
            order["assigned"] = "-"

            robot.order = None

            previous_status = "Available"

            self.reassigned_orders += 1

            self.log_event(
                robot_id,
                "ORDER_RELEASED",
                f"{order['id']} returned to "
                "priority queue following fault"
            )

            self.add_alert(
                f"{order['id']} released for reassignment"
            )

        # A robot carrying cargo retains it.
        # Inventory cannot be transferred remotely.

        self.faults[robot_id] = {
            "type": fault_type,
            "previous_status": previous_status,
            "recovery_tick": (
                self.tick + RECOVERY_TICKS
            )
        }

        robot.status = "Fault"
        robot.planned_route = []
        robot.destination = None
        robot.previous_path = None
        robot.route_available = False

        self.log_event(
            robot_id,
            "FAULT_DETECTED",
            fault_type
        )

        self.add_alert(
            f"{robot_id}: {fault_type}"
        )

        return True

    # ======================================
    # ROBOT RECOVERY
    # ======================================

    def recover_robot(self, robot_id):

        if robot_id not in self.faults:

            return False

        robot = next(
            r for r in self.robots
            if r.robot_id == robot_id
        )

        fault = self.faults.pop(robot_id)

        robot.status = fault["previous_status"]
        robot.route_available = True
        robot.previous_path = None

        self.recovered_faults += 1

        self.log_event(
            robot_id,
            "FAULT_RECOVERED",
            fault["type"]
        )

        self.add_alert(
            f"{robot_id}: Successfully recovered"
        )

        return True

    def check_recovery(self):

        for robot_id, fault in list(
            self.faults.items()
        ):

            if (
                self.tick + 1
                >= fault["recovery_tick"]
            ):

                self.recover_robot(robot_id)

    def recovery_remaining(self, robot):

        fault = self.faults.get(
            robot.robot_id
        )

        if fault is None:
            return 0

        return max(
            0,
            (
                fault["recovery_tick"]
                - self.tick
            ) * MOVE_INTERVAL
        )

    # ======================================
    # PREVENT FAULTED ROBOTS FROM MOVING
    # ======================================

    def update_robot(self, robot):

        if robot.robot_id in self.faults:

            return

        super().update_robot(robot)

    def charge_robot(self, robot, final=False):

        if robot.robot_id in self.faults:

            return

        super().charge_robot(robot, final)

    def refresh_routes(self):

        super().refresh_routes()

        for robot in self.robots:

            if robot.robot_id in self.faults:

                robot.planned_route = []
                robot.destination = None
                robot.route_available = False

    # ======================================
    # EMERGENCY STOP RECORD
    # ======================================

    def emergency_stop(self):

        self.emergency_stops += 1

        self.log_event(
            "SYSTEM",
            "EMERGENCY_STOP",
            "Entire simulated fleet stopped"
        )

        self.add_alert(
            "EMERGENCY STOP ACTIVATED"
        )

    def emergency_release(self):

        self.log_event(
            "SYSTEM",
            "EMERGENCY_STOP_RELEASED",
            "Emergency stop released; "
            "operator resume required"
        )

        self.add_alert(
            "Emergency stop released"
        )

    # ======================================
    # EXTENDED PERFORMANCE REPORT
    # ======================================

    def report(self):

        super().report()

        print("\n--- Fault Performance ---")

        print(
            f"Total faults: {self.total_faults}"
        )

        print(
            f"Recovered faults: "
            f"{self.recovered_faults}"
        )

        print(
            f"Orders released: "
            f"{self.reassigned_orders}"
        )

        print(
            f"Emergency stops: "
            f"{self.emergency_stops}"
        )

    def finish_logging(self):

        if self.logger and not self.summary_saved:

            self.log_event(
                "SYSTEM",
                "FAULT_SUMMARY",
                f"Faults: {self.total_faults}; "
                f"Recovered: {self.recovered_faults}; "
                f"Orders released: "
                f"{self.reassigned_orders}; "
                f"Emergency stops: "
                f"{self.emergency_stops}"
            )

        super().finish_logging()

    def update(self):

        self.check_recovery()

        super().update()


# ==========================================
# GRAPHICAL FAULT CONTROL CENTRE
# ==========================================

def main():

    pygame.init()

    CW, CH = 1600, 1000

    display = pygame.display.Info()

    window = pygame.display.set_mode(
        (
            min(CW, display.current_w - 40),
            min(CH, display.current_h - 80)
        ),
        pygame.RESIZABLE
    )

    screen = pygame.Surface((CW, CH))

    pygame.display.set_caption(
        "AutoRoute Pro v0.10.3 | "
        "Fleet Fault Control Centre"
    )

    clock = pygame.time.Clock()

    fonts = {
        size: pygame.font.SysFont(
            "Arial",
            size,
            bold=size >= 21
        )

        for size in (12, 14, 16, 18, 21, 28)
    }

    fleet = FaultFleet()

    running = True
    active = False
    paused = False
    emergency = False

    show_routes = True
    show_trails = False

    selected_robot = 0

    accumulator = 0
    offset = 0

    CELL = 42
    GX, GY = 20, 125

    DX = 880
    DW = 700

    # ======================================
    # BUTTONS
    # ======================================

    start_btn = pygame.Rect(
        20, 945, 120, 40
    )

    pause_btn = pygame.Rect(
        150, 945, 110, 40
    )

    reset_btn = pygame.Rect(
        270, 945, 100, 40
    )

    routes_btn = pygame.Rect(
        380, 945, 130, 40
    )

    trails_btn = pygame.Rect(
        520, 945, 130, 40
    )

    stop_btn = pygame.Rect(
        660, 945, 200, 40
    )

    robot_buttons = [
        pygame.Rect(
            DX + 15 + i * 220,
            548, 210, 32
        )

        for i in range(3)
    ]

    motor_btn = pygame.Rect(
        DX + 15, 590, 210, 36
    )

    navigation_btn = pygame.Rect(
        DX + 235, 590, 210, 36
    )

    recover_btn = pygame.Rect(
        DX + 455, 590, 225, 36
    )

    speed_buttons = [
        pygame.Rect(
            1100 + i * 96,
            945, 85, 40
        )

        for i in range(len(SPEED_OPTIONS))
    ]

    # ======================================
    # DRAWING FUNCTIONS
    # ======================================

    def text(value, x, y, colour=WHITE, size=16):

        rendered = fonts[size].render(
            str(value), True, colour
        )

        screen.blit(rendered, (x, y))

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
            border_radius=5
        )

        rendered = fonts[14].render(
            label, True, WHITE
        )

        screen.blit(
            rendered,
            rendered.get_rect(
                center=rect.center
            )
        )

    def center(position):

        return (
            GX + position[0] * CELL + CELL // 2,
            GY + position[1] * CELL + CELL // 2
        )

    def cell(position, colour, label=""):

        x, y = position

        rect = pygame.Rect(
            GX + x * CELL,
            GY + y * CELL,
            CELL - 2,
            CELL - 2
        )

        pygame.draw.rect(
            screen,
            colour,
            rect,
            border_radius=3
        )

        if label:

            rendered = fonts[14].render(
                label, True, WHITE
            )

            screen.blit(
                rendered,
                rendered.get_rect(
                    center=rect.center
                )
            )

    # ======================================
    # WAREHOUSE VISUALISATION
    # ======================================

    def draw_warehouse():

        for y in range(HEIGHT):

            for x in range(WIDTH):

                cell(
                    (x, y),
                    RACK if (x, y) in OBSTACLES
                    else PANEL
                )

        for i, order in enumerate(fleet.orders):

            if order["status"] in (
                "Pending", "Assigned"
            ):

                colour = {
                    "Urgent": RED,
                    "High": ORANGE,
                    "Normal": PURPLE
                }[order["priority"]]

                cell(
                    order["pickup"],
                    colour,
                    f"P{i + 1}"
                )

            if order["status"] != "Delivered":

                cell(
                    order["delivery"],
                    GREEN,
                    f"D{i + 1}"
                )

        for i, robot in enumerate(fleet.robots):

            cell(robot.home, GRID, f"H{i + 1}")

            cell(robot.charger, YELLOW, f"C{i + 1}")

            if (
                show_trails
                and len(robot.movement_history) > 1
            ):

                colour = tuple(
                    int(c * 0.45)
                    for c in robot.colour
                )

                pygame.draw.lines(
                    screen,
                    colour,
                    False,
                    [
                        center(p)
                        for p in robot.movement_history
                    ],
                    2
                )

            if (
                show_routes
                and len(robot.planned_route) > 1
            ):

                pygame.draw.lines(
                    screen,
                    robot.colour,
                    False,
                    [
                        center(p)
                        for p in robot.planned_route
                    ],
                    4
                )

            if (
                show_routes
                and robot.destination is not None
            ):

                pygame.draw.circle(
                    screen,
                    robot.colour,
                    center(robot.destination),
                    CELL // 2 - 3,
                    3
                )

        for i, robot in enumerate(fleet.robots):

            faulty = (
                robot.robot_id in fleet.faults
            )

            cell(
                robot.position,
                RED if faulty else robot.colour,
                f"F{i + 1}" if faulty
                else f"R{i + 1}"
            )

        legend = [
            ("Normal", PURPLE),
            ("High", ORANGE),
            ("Urgent", RED),
            ("Delivery", GREEN),
            ("Charger", YELLOW),
            ("Dock", GRID)
        ]

        for i, (label, colour) in enumerate(legend):

            x = 20 + i * 135

            panel(x, 768, 12, 12, colour)

            text(
                label,
                x + 20, 764,
                GREY, 14
            )

    # ======================================
    # PERFORMANCE INDICATORS
    # ======================================

    def draw_kpis():

        values = [
            (
                "Orders completed",
                f"{fleet.completed()}/{TOTAL_ORDERS}"
            ),
            (
                "Active faults",
                len(fleet.faults)
            ),
            (
                "Total faults",
                fleet.total_faults
            ),
            (
                "Recovered faults",
                fleet.recovered_faults
            ),
            (
                "Orders released",
                fleet.reassigned_orders
            ),
            (
                "Weight moved",
                f"{sum(r.total_weight for r in fleet.robots)} kg"
            ),
            (
                "Robots docked",
                f"{fleet.docked()}/3"
            )
        ]

        for i, (label, value) in enumerate(values):

            x = 20 + i * 224

            panel(x, 58, 216, 55)

            text(label, x + 10, 63, GREY, 14)

            text(value, x + 10, 83, WHITE, 21)

    # ======================================
    # ROBOT DASHBOARDS
    # ======================================

    def draw_robot(robot, index):

        x = DX
        y = 125 + index * 130

        faulty = robot.robot_id in fleet.faults

        panel(x, y, DW, 122)

        pygame.draw.rect(
            screen,
            RED if faulty else robot.colour,
            (x + 1, y + 1, DW - 2, 120),
            2,
            border_radius=6
        )

        text(
            robot.robot_id,
            x + 15, y + 8,
            WHITE, 21
        )

        fault = fleet.faults.get(robot.robot_id)

        status = (
            fault["type"]
            if faulty
            else robot.status
        )

        text(
            status,
            x + 355, y + 12,
            RED if faulty else GREEN,
            16
        )

        ratio = robot.battery / MAX_BATTERY

        panel(x + 15, y + 39, 570, 12, GRID)

        battery_colour = (
            GREEN if ratio > 0.5
            else YELLOW if ratio > 0.2
            else RED
        )

        panel(
            x + 15, y + 39,
            int(570 * ratio), 12,
            battery_colour
        )

        text(
            f"{ratio * 100:.2f}%",
            x + 600, y + 34,
            WHITE, 14
        )

        order_id = (
            robot.order["id"]
            if robot.order else "-"
        )

        priority = (
            robot.order["priority"]
            if robot.order else "-"
        )

        text(
            f"Order: {order_id} | "
            f"Priority: {priority} | "
            f"Cargo: {robot.cargo or 'Empty'}",
            x + 15, y + 59,
            GREY, 14
        )

        if faulty:

            details = (
                f"Recovery in "
                f"{fleet.recovery_remaining(robot):.2f}s"
            )

        elif not robot.route_available:

            details = "Route temporarily blocked"

        elif robot.destination is not None:

            details = (
                f"Target: {robot.destination} | "
                f"Remaining: "
                f"{robot.remaining_distance()} cells | "
                f"Energy: "
                f"{robot.remaining_energy()} pts"
            )

        else:

            details = "No active destination"

        text(
            details,
            x + 15, y + 80,
            RED if faulty else robot.colour,
            14
        )

        text(
            f"Steps: {robot.steps} | "
            f"Waits: {robot.waits} | "
            f"Charges: {robot.charging_sessions} | "
            f"Reroutes: {robot.reroutes} | "
            f"Deliveries: {robot.deliveries}",
            x + 15, y + 101,
            WHITE, 14
        )

    # ======================================
    # FAULT CONTROL PANEL
    # ======================================

    def draw_fault_controls():

        panel(DX, 520, DW, 115)

        text(
            "Fault Injection Controls",
            DX + 15, 524,
            WHITE, 16
        )

        for i, rect in enumerate(robot_buttons):

            colour = (
                BLUE if i == selected_robot
                else GRID
            )

            button(
                rect,
                fleet.robots[i].robot_id,
                colour
            )

        robot = fleet.robots[selected_robot]

        can_inject = (
            active
            and not emergency
            and robot.status != "Docked"
            and robot.robot_id not in fleet.faults
        )

        button(
            motor_btn,
            "Motor Failure",
            RED if can_inject else GRID
        )

        button(
            navigation_btn,
            "Navigation Failure",
            ORANGE if can_inject else GRID
        )

        button(
            recover_btn,
            "Recover Robot",
            GREEN
            if active
            and not emergency
            and robot.robot_id in fleet.faults
            else GRID
        )

    # ======================================
    # LIVE INVENTORY TABLE
    # ======================================

    def draw_inventory():

        nonlocal offset

        x, y = DX, 645

        panel(x, y, DW, 280)

        text(
            "Live Priority Inventory",
            x + 15, y + 10,
            WHITE, 21
        )

        cols = [
            x + 15,
            x + 125,
            x + 220,
            x + 350,
            x + 500
        ]

        headers = [
            "Order", "Weight",
            "Priority", "Robot", "Status"
        ]

        for col, header in zip(cols, headers):

            text(header, col, y + 40, GREY, 14)

        status_rank = {
            "In transit": 0,
            "Assigned": 1,
            "Pending": 2,
            "Delivered": 3
        }

        orders = sorted(
            fleet.orders,

            key=lambda o: (
                status_rank[o["status"]],
                PRIORITY[o["priority"]],
                o["id"]
            )
        )

        offset = min(
            offset,
            max(0, len(orders) - 10)
        )

        for i, order in enumerate(
            orders[offset:offset + 10]
        ):

            row_y = y + 62 + i * 21

            values = [
                order["id"],
                f"{order['weight']} kg",
                order["priority"],
                order["assigned"],
                order["status"]
            ]

            for j, (col, value) in enumerate(
                zip(cols, values)
            ):

                colour = WHITE

                if j == 2:

                    colour = {
                        "Urgent": RED,
                        "High": ORANGE,
                        "Normal": GREY
                    }[value]

                elif j == 4:

                    colour = (
                        GREEN
                        if value == "Delivered"
                        else YELLOW
                        if value == "In transit"
                        else GREY
                    )

                text(
                    value,
                    col, row_y,
                    colour, 14
                )

    # ======================================
    # FAULT EVENT LOG
    # ======================================

    def draw_alerts():

        panel(20, 793, 840, 132)

        text(
            "Operational Alert Log",
            32, 800,
            WHITE, 18
        )

        alerts = fleet.alerts[-4:]

        if not alerts:

            text(
                "No faults detected",
                32, 830,
                GREEN, 14
            )

        for i, alert in enumerate(alerts):

            text(
                alert,
                32, 830 + i * 21,
                YELLOW, 14
            )

    # ======================================
    # MAIN LOOP
    # ======================================

    while running:

        dt = clock.tick(60) / 1000

        if active and not paused and not emergency:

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

                offset = max(0, offset - event.y)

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

                # Space is an additional
                # emergency stop shortcut.

                if (
                    event.key == pygame.K_SPACE
                    and active
                    and not emergency
                ):

                    emergency = True
                    paused = True

                    fleet.emergency_stop()

            elif (
                event.type == pygame.MOUSEBUTTONDOWN
                and event.button == 1
            ):

                ww, wh = window.get_size()

                mouse = (
                    int(event.pos[0] * CW / ww),
                    int(event.pos[1] * CH / wh)
                )

                if (
                    start_btn.collidepoint(mouse)
                    and fleet.status == "Awaiting mission"
                ):

                    fleet.status = "Fleet operational"
                    fleet.start_logging()

                    active = True
                    paused = False
                    emergency = False
                    accumulator = 0

                elif (
                    pause_btn.collidepoint(mouse)
                    and active
                    and not emergency
                ):

                    paused = not paused

                    fleet.log_event(
                        "SYSTEM",
                        "MISSION_PAUSED"
                        if paused
                        else "MISSION_RESUMED",
                        "Operator changed simulation state"
                    )

                elif reset_btn.collidepoint(mouse):

                    if active:

                        fleet.status = "Mission reset"
                        fleet.finish_logging()

                    old_speed = fleet.speed

                    fleet = FaultFleet()

                    fleet.speed = old_speed

                    active = False
                    paused = False
                    emergency = False

                    accumulator = 0
                    offset = 0

                elif routes_btn.collidepoint(mouse):

                    show_routes = not show_routes

                elif trails_btn.collidepoint(mouse):

                    show_trails = not show_trails

                elif (
                    stop_btn.collidepoint(mouse)
                    and active
                ):

                    if emergency:

                        emergency = False
                        paused = True

                        fleet.emergency_release()

                    else:

                        emergency = True
                        paused = True

                        fleet.emergency_stop()

                else:

                    for i, rect in enumerate(
                        robot_buttons
                    ):

                        if rect.collidepoint(mouse):

                            selected_robot = i

                    robot_id = (
                        fleet.robots[
                            selected_robot
                        ].robot_id
                    )

                    if active and not emergency:

                        if motor_btn.collidepoint(mouse):

                            fleet.inject_fault(
                                robot_id,
                                "Motor failure"
                            )

                        elif navigation_btn.collidepoint(mouse):

                            fleet.inject_fault(
                                robot_id,
                                "Navigation failure"
                            )

                        elif recover_btn.collidepoint(mouse):

                            fleet.recover_robot(robot_id)

                    for rect, speed in zip(
                        speed_buttons,
                        SPEED_OPTIONS
                    ):

                        if rect.collidepoint(mouse):

                            fleet.set_speed(speed)

        if not running:

            break

        if (
            active
            and not paused
            and not emergency
        ):

            updates = 0

            while (
                accumulator >= MOVE_INTERVAL
                and updates < 30
            ):

                accumulator -= MOVE_INTERVAL

                fleet.update()

                updates += 1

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
            "AutoRoute Pro | Fault Control Centre",
            20, 12,
            WHITE, 28
        )

        text(
            "v0.10.3",
            1470, 20,
            GREY, 16
        )

        text(
            f"Throughput: "
            f"{fleet.throughput():.2f} orders/min",
            1050, 15,
            GREEN, 16
        )

        draw_kpis()
        draw_warehouse()

        for i, robot in enumerate(fleet.robots):

            draw_robot(robot, i)

        draw_fault_controls()
        draw_inventory()
        draw_alerts()

        if emergency:

            panel(20, 125, 840, 40, RED)

            text(
                "EMERGENCY STOP ACTIVE",
                35, 134,
                WHITE, 21
            )

        panel(20, 933, 1560, 5, GRID)

        panel(
            20, 933,
            int(
                1560
                * fleet.completed()
                / TOTAL_ORDERS
            ),
            5, GREEN
        )

        button(
            start_btn,
            "Start Fleet",
            BLUE
            if fleet.status == "Awaiting mission"
            else GRID
        )

        button(
            pause_btn,
            "Resume" if paused else "Pause",
            GRID
        )

        button(reset_btn, "Reset", GRID)

        button(
            routes_btn,
            "Routes ON" if show_routes
            else "Routes OFF",
            BLUE if show_routes else GRID
        )

        button(
            trails_btn,
            "Trails ON" if show_trails
            else "Trails OFF",
            BLUE if show_trails else GRID
        )

        button(
            stop_btn,
            "RELEASE E-STOP"
            if emergency
            else "EMERGENCY STOP",
            RED
        )

        for rect, speed in zip(
            speed_buttons,
            SPEED_OPTIONS
        ):

            button(
                rect,
                f"{speed:g}x",
                BLUE
                if fleet.speed == speed
                else GRID
            )

        status = (
            "EMERGENCY STOP"
            if emergency
            else "Paused"
            if paused
            else fleet.status
        )

        text(
            status,
            875, 946,
            RED if emergency else GREEN,
            14
        )

        text(
            f"Sim: {fleet.elapsed:.1f}s | "
            f"Real: {fleet.real_elapsed:.1f}s",
            875, 965,
            WHITE, 12
        )

        text(
            f"CSV: "
            f"{'Saved' if fleet.summary_saved else 'Ready / recording'}"
            f" | Excel: {fleet.report_status}",
            1080, 37,
            GREY, 12
        )

        scaled = pygame.transform.smoothscale(
            screen,
            window.get_size()
        )

        window.blit(scaled, (0, 0))

        pygame.display.flip()

    pygame.quit()


if __name__ == "__main__":

    main()
