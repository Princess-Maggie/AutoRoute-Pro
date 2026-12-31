"""AutoRoute Pro v0.11.0 — local simulation-based digital twin."""

import time
from collections import deque

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from fleet_pro import (
    WIDTH, HEIGHT, OBSTACLES, MAX_BATTERY,
    MOVE_INTERVAL, TOTAL_ORDERS, SPEED_OPTIONS,
)
from fleet_maintenance import MaintenanceFleet, MAINTENANCE_BAYS
from predictive_maintenance import find_missions

st.set_page_config(
    page_title="AutoRoute | Digital Twin",
    page_icon="🤖",
    layout="wide",
)

TERMINAL_STATES = ("Mission completed", "Traffic stalled", "Mission reset")
ROBOT_COLOURS = ["#38a6ff", "#ffae42", "#20d8b6"]


def reset_session():
    old = st.session_state.get("fleet")
    if old is not None and old.logger and not old.summary_saved:
        old.status = "Mission reset"
        old.finish_logging()

    st.session_state.fleet = MaintenanceFleet(demo=False)
    st.session_state.mode = "Ready"
    st.session_state.credit = 0.0
    st.session_state.last_clock = time.monotonic()
    st.session_state.samples = deque(maxlen=6000)
    st.session_state.fault_samples = 0
    st.session_state.robot_samples = 0
    record_sample()


def record_sample():
    s = st.session_state
    f = s.fleet
    for r in f.robots:
        s.samples.append({
            "Time (s)": round(f.elapsed, 2),
            "Robot": r.robot_id,
            "Battery (%)": round(100 * r.battery / MAX_BATTERY, 2),
            "Health (%)": f.health(r)["weakest"],
            "Deliveries": r.deliveries,
        })

def advance():
    s = st.session_state
    f = s.fleet
    now = time.monotonic()
    dt = max(0.0, now - s.last_clock)
    s.last_clock = now

    if s.mode != "Running":
        return

    # Limit catch-up after a browser disconnect or a long rendering delay.
    # This is simulated time, not a hard real-time controller.
    f.real_elapsed += min(dt, 1.0)
    s.credit += min(dt, 1.0) * f.speed

    for _ in range(90):
        if s.credit < MOVE_INTERVAL:
            break

        s.credit -= MOVE_INTERVAL
        f.update()
        s.fault_samples += len(f.faults)
        s.robot_samples += len(f.robots)
        record_sample()

        if f.status in TERMINAL_STATES:
            s.mode = f.status
            s.credit = 0.0
            break

    st.session_state.credit = 0.0

def set_mode(mode):
    st.session_state.mode = mode
    st.session_state.last_clock = time.monotonic()
    st.session_state.credit = 0.0

def pair_trace(fig, positions, name, color, symbol="square", size=18,
               labels=None):
    if not positions:
        return
    xs, ys = zip(*positions)
    fig.add_trace(go.Scatter(
        x=xs, y=ys,
        mode="markers+text" if labels else "markers",
        text=labels,
        textposition="middle center",
        textfont=dict(size=10, color="white"),
        marker=dict(color=color, symbol=symbol, size=size),
        name=name,
        hovertemplate=name + " (%{x}, %{y})<extra></extra>",
    ))


def warehouse_chart(fleet, show_routes):
    fig = go.Figure()
    pair_trace(fig, sorted(OBSTACLES), "Storage racks", "#566275", size=15)

    pending = [
        o["pickup"] for o in fleet.orders
        if o["status"] in ("Pending", "Assigned")
    ]
    destinations = [
        o["delivery"] for o in fleet.orders
        if o["status"] != "Delivered"
    ]
    pair_trace(fig, pending, "Inventory pickup", "#ae75f7", "diamond", 14)
    pair_trace(fig, destinations, "Delivery zone", "#29c77a", "square", 14)
    pair_trace(fig, [r.home for r in fleet.robots], "Dock", "#657b94",
               labels=["H1", "H2", "H3"], size=24)
    pair_trace(fig, [r.charger for r in fleet.robots], "Charger", "#d9a51c",
               labels=["C1", "C2", "C3"], size=24)
    pair_trace(fig, list(MAINTENANCE_BAYS.values()), "Service bay", "#c66b36",
               labels=["M1", "M2", "M3"], size=24)

    for i, robot in enumerate(fleet.robots):
        colour = ROBOT_COLOURS[i]
        route = robot.planned_route
        if show_routes and len(route) > 1:
            xs, ys = zip(*route)
            fig.add_trace(go.Scatter(
                x=xs, y=ys, mode="lines",
                line=dict(color=colour, width=3, dash="dot"),
                name=f"{robot.robot_id} route",
                showlegend=False, hoverinfo="skip",
            ))

        faulty = robot.robot_id in fleet.faults
        fig.add_trace(go.Scatter(
            x=[robot.position[0]], y=[robot.position[1]],
            mode="markers+text",
            marker=dict(size=27, color="#ef4444" if faulty else colour,
                        line=dict(color="white", width=1.5)),
            text=[f"R{i+1}"], textposition="middle center",
            textfont=dict(color="black", size=11),
            name=robot.robot_id,
            hovertext=[robot.status],
            hovertemplate="%{hovertext}<extra>%{fullData.name}</extra>",
        ))

    fig.update_layout(
        template="plotly_dark", height=530,
        margin=dict(l=20, r=20, t=15, b=20),
        legend=dict(orientation="h", y=-0.08),
        xaxis=dict(range=[-0.5, WIDTH-0.5], dtick=1,
                   title="X", fixedrange=True),
        yaxis=dict(range=[HEIGHT-0.5, -0.5], dtick=1,
                   scaleanchor="x", scaleratio=1, title="Y", fixedrange=True),
        uirevision="warehouse",
    )
    return fig


def telemetry_chart(frame, column):
    fig = go.Figure()
    for i, (robot_id, df) in enumerate(frame.groupby("Robot", sort=True)):
        fig.add_trace(go.Scatter(
            x=df["Time (s)"], y=df[column], mode="lines",
            name=robot_id,
            line=dict(color=ROBOT_COLOURS[i], width=2),
        ))
    fig.update_layout(
        template="plotly_dark", height=290,
        margin=dict(l=20, r=20, t=10, b=10),
        xaxis_title="Simulated time (seconds)",
        yaxis_title=column,
        yaxis=dict(range=[0, 100]),
        legend=dict(orientation="h", y=1.13),
    )
    return fig

def telemetry_chart(frame, column):
    fig = go.Figure()
    for i, (robot_id, df) in enumerate(frame.groupby("Robot", sort=True)):
        fig.add_trace(go.Scatter(
            x=df["Time (s)"], y=df[column], mode="lines",
            name=robot_id,
            line=dict(color=ROBOT_COLOURS[i], width=2),
        ))
    fig.update_layout(
        template="plotly_dark", height=290,
        margin=dict(l=20, r=20, t=10, b=10),
        xaxis_title="Simulated time (seconds)",
        yaxis_title=column,
        yaxis=dict(range=[0, 100]),
        legend=dict(orientation="h", y=1.13),
    )
    return fig


def robot_details(f):
    cols = st.columns(3)
    for col, r in zip(cols, f.robots):
        with col:
            with st.container(border=True):
                st.subheader(r.robot_id)
                status = r.status
                if r.robot_id in f.faults:
                    status = f.faults[r.robot_id]["type"]
                    st.error(status)
                else:
                    st.write(status)

                battery = r.battery / MAX_BATTERY
                health = f.health(r)

                st.progress(max(0.0, min(1.0, battery)),
                            text=f"Battery: {battery*100:.2f}%")
                st.progress(health["weakest"] / 100,
                            text=f"Weakest component: {health['weakest']:.1f}%")
                st.caption(
                    f"Motor {health['motor']:.1f}% · "
                    f"Battery health {health['battery']:.1f}% · "
                    f"Sensor {health['sensor']:.1f}%"
                )
                st.write(
                    f"Deliveries: **{r.deliveries}** · "
                    f"Services: **{f.service_counts[r.robot_id]}**"
                )
                st.caption(
                    f"Cargo: {r.cargo or 'Empty'} · "
                    f"Movements: {r.steps} · Energy: {r.energy_used} pts"
                )
                if r.robot_id in f.faults:
                    st.caption(f"Recovery: {f.recovery_remaining(r):.2f}s")
                if r.robot_id in f.maintenance:
                    state = f.maintenance[r.robot_id]
                    st.caption(f"Maintenance: {state['stage']}")

# A Streamlit fragment refreshes the live controller without reloading
# the whole page or repeatedly scanning historical mission files.
@st.fragment(run_every=0.5)
def live_dashboard():
    s = st.session_state
    f = s.fleet

    controls = st.columns([1.2, 1.2, 1.2, 1.4, 1.2, 1.4])
    with controls[0]:
        if st.button("Start mission", disabled=s.mode != "Ready", use_container_width=True):
            f.demo = s.get("demo_services", False)
            f.status = "Fleet operational"
            f.start_logging()
            set_mode("Running")

    with controls[1]:
        if st.button(
            "Resume" if s.mode == "Paused" else "Pause",
            disabled=s.mode not in ("Running", "Paused"),
            use_container_width=True,
        ):
            target = "Paused" if s.mode == "Running" else "Running"
            f.log_event("SYSTEM", "MISSION_PAUSED" if target == "Paused"
                        else "MISSION_RESUMED", "Digital twin control")
            set_mode(target)

        if st.button("Reset", use_container_width=True):
            reset_session()
            st.rerun()

    with controls[3]:
        if st.button(
            "Release E-stop" if s.mode == "Emergency" else "E-STOP",
            disabled=s.mode not in ("Running", "Paused", "Emergency"),
            type="primary", use_container_width=True,
        ):
            if s.mode == "Emergency":
                f.emergency_release()
                set_mode("Paused")
            else:
                f.emergency_stop()
                set_mode("Emergency")

    with controls[4]:
        speed = st.selectbox("Speed", SPEED_OPTIONS,
                             index=SPEED_OPTIONS.index(f.speed),
                             format_func=lambda value: f"{value:g}×")
        if speed != f.speed:
            f.set_speed(speed)
            s.credit = 0.0
            s.last_clock = time.monotonic()

    with controls[5]:
        st.checkbox("Demo servicing", key="demo_services", disabled=s.mode != "Ready")
        show_routes = st.checkbox("Show routes", value=True, key="show_routes")

# operator controls
    a, b, c, d = st.columns([1.4, 1.4, 1.3, 1.3])
    with a:
        selected = st.selectbox("Robot", [r.robot_id for r in f.robots])
    selected_robot = next(r for r in f.robots if r.robot_id == selected)
    can_control = s.mode in ("Running", "Paused")
    with b:
        fault = st.selectbox("Fault type", ["Motor failure", "Navigation failure"])
        if st.button("Inject fault", disabled=not can_control, use_container_width=True):
            f.inject_fault(selected, fault)
    with c:
        st.caption("Recovery")
        if st.button("Recover robot", disabled=not can_control or selected not in f.faults,
                     use_container_width=True):
            f.recover_robot(selected)
    with d:
        st.caption("Maintenance")
        if st.button("Request service", disabled=not can_control,
                     use_container_width=True):
            f.request_service(selected_robot)

    advance()

    if s.mode == "Emergency":
        st.error("SIMULATED EMERGENCY STOP — release, then resume.")
    elif s.mode == "Mission completed":
        st.success("Mission completed — all deliveries finished and robots docked.")
    elif s.mode == "Traffic stalled":
        st.error("Mission stopped: traffic stalled. Reset to start a new mission.")
    else:
        st.caption(f"{s.mode} · {f.status} · Simulated time {f.elapsed:.2f}s")

    kpi = st.columns(5)
    kpi[0].metric("Deliveries", f"{f.completed()}/{TOTAL_ORDERS}")
    kpi[1].metric("Docked", f"{f.docked()}/3")
    availability = (100 * (1-s.fault_samples/s.robot_samples)
                    if s.robot_samples else None)
    kpi[2].metric("Fault availability", f"{availability:.1f}%"
                  if availability is not None else "—")
    kpi[3].metric("Throughput / sim min", f"{f.throughput():.1f}")
    kpi[4].metric("Completed services", sum(f.service_counts.values()))
    st.progress(f.completed() / TOTAL_ORDERS)

    main, side = st.columns([2, 1])
    with main:
        st.subheader("Warehouse")
        st.plotly_chart(warehouse_chart(f, show_routes),
                        use_container_width=True, key="warehouse_map")
    with side:
        st.subheader("Operational alerts")
        if not f.alerts:
            st.caption("No alerts recorded.")
        else:
            for alert in reversed(f.alerts[-10:]):
                st.text(alert)
        st.subheader("Service queue")
        if f.maintenance:
            st.dataframe(pd.DataFrame([
                {"Robot": rid, "Stage": state["stage"],
                 "Reason": state["reason"]}
                for rid, state in f.maintenance.items()
            ]), hide_index=True, use_container_width=True)
        else:
            st.caption("No maintenance pending.")
        st.caption(
            f"Faults: {f.total_faults} · Recovered: {f.recovered_faults} · "
            f"E-stops: {f.emergency_stops}"
        )

    st.subheader("Fleet condition")
    robot_details(f)

    frame = pd.DataFrame(list(s.samples))
    left, right = st.columns(2)
    with left:
        st.subheader("Battery history")
        st.plotly_chart(telemetry_chart(frame, "Battery (%)"),
                        use_container_width=True, key="battery_chart")
    with right:
        st.subheader("Component health history")
        st.plotly_chart(telemetry_chart(frame, "Health (%)"),
                        use_container_width=True, key="health_chart")

    st.subheader("Inventory")
    inventory = pd.DataFrame([
        {"Order": o["id"], "Priority": o["priority"],
         "Weight (kg)": o["weight"], "Status": o["status"],
         "Assigned robot": o["assigned"],
         "Pickup": str(o["pickup"]), "Delivery": str(o["delivery"])}
        for o in f.orders
    ])
    st.dataframe(inventory, use_container_width=True, hide_index=True)
    st.caption(f"{len(f.future_orders)} scheduled arrivals remaining.")
    st.caption("Availability excludes faulted samples; maintenance and paused wall time are not counted as fault downtime.")


def history_dashboard():
    st.subheader("Completed mission history")
    st.button("Refresh saved missions")
    missions = find_missions()
    if not missions:
        st.info("Complete a mission to see historical comparison data.")
        return


def history_dashboard():
    st.subheader("Completed mission history")
    st.button("Refresh saved missions")
    missions = find_missions()
    if not missions:
        st.info("Complete a mission to see historical comparison data.")
        return

    rows = []
    for mission_id, info in sorted(
        missions.items(), key=lambda item: item[1]["modified"]
    ):
        summary = info["summary"]
        rows.append({
            "Mission": mission_id,
            "Deliveries": float(summary.get("Completed Orders") or 0),
            "Duration (sim s)": float(summary.get("Mission Duration Seconds") or 0),
            "Energy (points)": float(summary.get("Total Energy Used") or 0),
            "Charging sessions": float(summary.get("Total Charging Sessions") or 0),   
            "Robots docked": float(summary.get("Robots Docked") or 0),
        })
    df = pd.DataFrame(rows)
    st.dataframe(df, hide_index=True, use_container_width=True)

    col1, col2 = st.columns(2)
    with col1:
        st.subheader("Mission duration")
        st.bar_chart(df.set_index("Mission")["Duration (sim s)"])
    with col2:
        st.subheader("Energy used")
        st.bar_chart(df.set_index("Mission")["Energy (points)"])

    st.subheader("Completed maintenance services")
    from predictive_maintenance import load_history
    history = load_history()
    if history:
        st.dataframe(pd.DataFrame([
            {"Date": entry["timestamp"], "Robot": entry["robot_id"],
             "Service": entry["service"]}
            for entry in history
        ]), hide_index=True, use_container_width=True)
    else:
        st.caption("No completed maintenance records yet.")

st.title("AutoRoute | Digital Twin")
st.caption("v0.11.0 · Local warehouse simulation")

if "fleet" not in st.session_state:
    try:
        reset_session()
    except (OSError, ValueError, KeyError) as error:
        st.error(f"Cannot load fleet history: {error}")
        st.stop()

live_tab, history_tab = st.tabs(["Live control centre", "Historical performance"])
with live_tab:
    live_dashboard()
with history_tab:
    history_dashboard()
