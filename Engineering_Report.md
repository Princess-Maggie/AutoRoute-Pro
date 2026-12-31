
# AutoRoute Pro — Engineering Technical Report

**Author:** Katie Moore  
**Project:** Autonomous Mobile Robot Fleet Management and Simulation-Based Digital Twin  
**Software version:** 0.12.0  
**Document revision:** 1.0  
**Classification:** Educational Engineering Portfolio Project

---

## 1. Abstract

AutoRoute Pro is a Python-based engineering simulation that investigates the coordination of three autonomous mobile robots (AMRs) in a warehouse environment.

The system combines A* pathfinding, priority-based inventory allocation, battery management, fault recovery, component wear modelling, automated maintenance, a browser-based digital twin and an SQLite database.

The design demonstrates how manufacturing, robotics, systems, reliability and software engineering principles can be integrated into a single operational model.

Automated tests examine representative functional requirements. Reference controller runs completed all 21 scheduled deliveries and returned three robots to their docks.

The results are simulation outcomes and do not establish physical robot performance or industrial safety compliance.

---

## 2. Introduction and Problem Statement

Warehouse automation requires coordination of material transport, shared travel space, available energy and operational equipment.

Uncoordinated fleets may experience:

- Conflicting navigation routes.
- Incomplete delivery assignments.
- Excessive charging interruptions.
- Equipment downtime.
- Reduced operational productivity.
- Inefficient workload distribution.

This project investigates the problem using a discrete grid-based warehouse model.

Rather than modelling detailed vehicle dynamics, it concentrates on supervisory control: deciding which robot should perform each task, how it should move, when it should recharge and how faults and servicing affect availability.

A software simulation was selected to permit repeatable experiments without requiring physical robots, industrial sensors or a manufacturing facility.

---

## 3. Project Aims and Objectives

The primary aim is to design, implement and verify an integrated AMR fleet-management prototype.

### 3.1 Objectives

1. Coordinate three autonomous robots in a shared warehouse.
2. Allocate inventory using job priority, route distance and energy feasibility.
3. Maintain robot separation and avoid static obstacles.
4. Schedule charging and final docking.
5. Simulate faults, recovery and order reassignment.
6. Model component wear and schedule maintenance.
7. Record telemetry for reliability and operational analysis.
8. Present the running simulation through a digital twin dashboard.
9. Store historical mission data in a relational database.
10. Verify selected engineering requirements through automated tests.

### 3.2 Scope

The project excludes physical control hardware, validated motor dynamics, real battery chemistry, industrial communication protocols and safety certification.

---

## 4. System Design Specification

| Parameter | Design Value |
|---|---:|
| Warehouse dimensions | 20 × 15 cells |
| Total grid cells | 300 |
| Autonomous robots | 3 |
| Initial orders | 15 |
| Scheduled arrivals | 6 |
| Total orders | 21 |
| Maximum payload per robot | 10 kg |
| Maximum battery capacity | 160 simulated points |
| Energy consumption per cell movement | 2 simulated points |
| Required planning reserve | 12 simulated points |
| Charging increment | 10 points per charging tick |
| Simulation tick duration | 0.12 simulated seconds |
| Dedicated charging stations | 3 |
| Dedicated maintenance bays | 3 |
| Demonstration servicing duration | 3 simulated seconds |
| Delivery priorities | Urgent, High, Normal |

Grid dimensions are expressed in cells rather than metres. A physical distance scale has not been specified, so travel speed and motor power cannot be inferred.

---

## 5. Functional Requirements

| Requirement ID | Engineering Requirement | Verification |
|---|---|---|
| FR01 | Initialise exactly three unique robots | T01 |
| FR02 | Avoid static warehouse obstacles | T02 |
| FR03 | Avoid observed shared-cell occupancy | T03 |
| FR04 | Keep battery points within limits | T04 |
| FR05 | Reject orders exceeding 10 kg | T05 |
| FR06 | Prefer urgent orders under otherwise equal feasible conditions | T06 |
| FR07 | Use three dedicated chargers adjacent to robot homes | T07 |
| FR08 | Immobilise robots while faulted | T08 |
| FR09 | Recover simulated faults automatically | T09 |
| FR10 | Complete demonstration maintenance at designated bays | T10 |
| FR11 | Complete all scheduled deliveries in the test mission | T11 |
| FR12 | Return three robots to their home docks | T12 |
| FR13 | Prevent duplicate imports of unchanged mission logs | T13 |

These requirements establish measurable acceptance criteria for selected simulation scenarios, not exhaustive industrial operating requirements.

---

## 6. System Architecture

AutoRoute Pro uses a modular architecture to separate core robot control, fault handling, maintenance, visualisation and data analysis.

| Software Module | Engineering Responsibility |
|---|---|
| fleet_pro.py | Navigation, dispatch, charging and docking |
| fleet_faults.py | Fault injection and recovery |
| fleet_maintenance.py | Service scheduling and maintenance state control |
| data_logger.py | CSV mission telemetry and event records |
| excel_dashboard.py | Excel performance reporting |
| fleet_analytics.py | Reliability and fleet performance measures |
| predictive_maintenance.py | Cumulative wear modelling and service history |
| digital_twin.py | Live browser-based control centre |
| fleet_database.py | SQLite import and historical analytics |
| test_autoroute.py | Automated engineering verification |

Object-oriented inheritance permits fault and maintenance functionality to extend the existing fleet controller.

Data-processing modules use saved logs, reducing the need to modify navigation code when adding engineering reports.

The browser dashboard uses the same maintenance-controller logic as the warehouse simulator. It is an alternative interface to the software model, not an external physical robot connection.

---

## 7. Autonomous Navigation

### 7.1 Warehouse Representation

The warehouse is represented as a two-dimensional grid.

Each robot occupies one cell, has a fixed home and dedicated charger, and travels between inventory pickup points, delivery zones and service bays.

Movements occur only between orthogonally adjacent cells.

### 7.2 A* Pathfinding

A* uses the evaluation function:

    f(n) = g(n) + h(n)

Where:

- g(n) is the accumulated movement cost.
- h(n) is the estimated remaining cost.

For a node (x, y) and goal (xg, yg), the Manhattan-distance heuristic is:

    h(n) = |x - xg| + |y - yg|

Manhattan distance is appropriate because diagonal movements are not permitted and movement between adjacent cells has a unit path cost.

### 7.3 Collision Management

Route planning accounts for static obstacles and reserved charging, home and maintenance cells.

Before movement, the controller also considers the current positions of the other robots.

The fleet updates robots sequentially and rotates the update order between ticks.

A blocked or energetically infeasible movement causes a wait rather than an unrestricted move.

This reduces conflicts in the tested scenarios. It does not prove that all warehouse layouts or order sequences are deadlock-free.

---

## 8. Inventory and Battery Management

Orders progress through four operational states:

1. Pending.
2. Assigned.
3. In transit.
4. Delivered.

The controller ranks feasible orders according to:

1. Highest delivery priority.
2. Shortest feasible pickup route.
3. Inventory identifier as a deterministic tie-breaker.

An order exceeding the 10 kg payload limit is excluded.

### 8.1 Energy Feasibility

A robot must have sufficient battery points for its pickup route, delivery route, route to the assigned charger and reserve.

    Required energy =
    2 × (pickup steps + delivery steps + charger steps) + 12

For example, a mission with:

- Pickup distance: 6 cells
- Delivery distance: 18 cells
- Charger-return distance: 7 cells

Requires:

    2 × (6 + 18 + 7) + 12
    = 74 battery points

A robot with 80 available points meets this planning requirement.

Actual movement is checked separately against the current route and occupied cells.

### 8.2 Charging and Docking

Each robot returns to its dedicated charger.

Charging adds 10 points per simulated charging tick, capped at 160 points.

The final docking sequence charges the robot before moving one cell back to its adjacent home.

Its final displayed battery can therefore be:

    (160 - 2) / 160 × 100 = 98.75%

The last movement consumes energy after charging has reached 100%.

Battery values are simulated units, not measurements of voltage, capacity in ampere-hours or energy in kWh.

---

## 9. Fault Detection and Recovery

The fault-enabled controller allows motor and navigation faults to be injected.

Affected robots stop moving until recovery.

If an order has not yet been collected, the controller releases it to the pending queue.

Cargo already collected remains with the robot. This avoids representing a physical transfer that the model does not support.

Automatic recovery is configured for approximately three simulated seconds, or 25 movement ticks.

The operator can also initiate recovery manually.

### 9.1 Emergency Stop

Emergency stop pauses simulation advancement and requires release followed by operator resume.

It is an educational software control, not a safety-rated industrial emergency stop.

---

## 10. Reliability and Operational Analytics

The system records:

- Battery levels.
- Robot positions.
- Operational status.
- Movements.
- Deliveries.
- Transported weight.
- Waits and reroutes.
- Charging sessions.
- Fault events.

### 10.1 Key Performance Indicators

| Indicator | Calculation or Definition |
|---|---|
| Order completion (%) | Completed orders / total orders × 100 |
| Throughput | Completed orders / simulated mission minutes |
| Fault availability (%) | Non-faulted robot samples / total robot samples × 100 |
| Fault downtime | Observed faulted samples × tick duration |
| Estimated MTTR | Mean observed completed fault episode duration |
| Productive utilisation (%) | Samples classified as collecting or delivering / total samples × 100 |
| Energy per delivery | Total battery points consumed / completed deliveries |
| Workload share (%) | Robot deliveries / fleet deliveries × 100 |

In a three-robot mission, total robot exposure is three times the simulated elapsed mission time, provided every robot is sampled once per tick.

Fault availability excludes faulted time but does not classify charging, servicing or an operator pause as a hardware failure.

MTTR is an estimate based on sampled simulation states. Events occurring between samples can be missed.

These metrics must not be interpreted as measured industrial equipment reliability.

---

## 11. Predictive Maintenance

An illustrative condition model uses cumulative usage rather than measured failure data.

Let:

- S = movements since service.
- E = battery points consumed.
- C = charging sessions.
- Fm = recorded motor faults.
- Fs = recorded sensor faults.

### 11.1 Motor Health

    Motor health =
    100 - (100 × S / 2500) - 6 × Fm

### 11.2 Battery Health

    Battery health =
    100 - (70 × E / 10000) - (30 × C / 60)

### 11.3 Sensor Health

    Sensor health =
    100 - (100 × S / 5000) - 8 × Fs

Each component health value is limited to 0–100%.

### 11.4 Overall Component Health

    Overall health =
    0.40 × motor health
    + 0.35 × battery health
    + 0.25 × sensor health

Maintenance priority is determined by the weakest component instead of the weighted average, preventing an impaired component from being concealed by healthier ones.

### 11.5 Maintenance Thresholds

| Weakest Component Health | Classification |
|---|---|
| Above 70% | Operational |
| Above 40% to 70% | Inspection recommended |
| 40% or below | Maintenance required |

A linear projection of simulated wear estimates the number of comparable missions before a component reaches the service threshold.

It is not a predicted hardware failure date.

Wear coefficients and thresholds are modelling assumptions chosen for the simulation. Without physical condition data, they cannot be validated as a genuine prognostic model.

---

## 12. Automated Maintenance Scheduling

The maintenance controller permits a robot to complete any collected delivery before servicing.

Uncollected assignments can return to the pending queue.

The maintenance process consists of:

1. Maintenance request generation.
2. Assessment of available battery.
3. Completion of collected deliveries.
4. Travel to the dedicated maintenance bay.
5. Entry into the maintenance queue.
6. Simulated servicing.
7. Component wear baseline restoration.
8. Battery recharging.
9. Return to operation or final docking.

Only one robot services at a time, with priority among ready robots determined by weakest component health and request order.

Historical usage is retained, and completed mission service records can be persisted.

Demonstration mode deliberately schedules a service after a robot completes a delivery so the maintenance workflow can be tested without running many wear-accumulation missions.

---

## 13. Digital Twin Dashboard

The digital twin is a Streamlit interface to the running warehouse software model.

It provides:

- Robot positions.
- Live navigation routes.
- Warehouse inventory.
- Battery levels.
- Component health.
- Fault notifications.
- Maintenance queues.
- Delivery progress.
- Historical performance charts.

The interface refreshes periodically. The simulation advances in discrete ticks and supports selectable execution speeds.

Simulation time is distinct from wall-clock execution time.

The dashboard is not a deterministic hard-real-time controller and does not receive telemetry from physical robots.

---

## 14. Database and Data Architecture

SQLite is used to store and query historical mission records.

| Table or View | Function |
|---|---|
| missions | One record per imported mission |
| telemetry | Numbered robot samples linked to mission ID |
| events | Numbered event records linked to mission ID |
| service_history | Imported completed maintenance records |
| robot_performance | Final robot telemetry per mission |
| fault_events | Fault and recovery event filter |
| maintenance_events | Maintenance event filter |
| order_events | Events containing inventory identifiers |

Mission identifiers and source-file fingerprints prevent reimporting unchanged mission logs.

Changed records are replaced in a transaction to avoid partial imported states.

The viewer can periodically import saved logs.

Unfinished missions without summary files are not imported, and the order-events view is not a complete order master table.

---

## 15. Engineering Validation Methodology

The automated validation suite uses Python's unittest framework.

Tests inspect:

- Robot initialisation.
- Movement history.
- Occupied positions after movements.
- Sampled battery levels.
- Payload limits.
- Priority allocation.
- Dedicated stations.
- Fault recovery.
- Maintenance.
- Mission completion.

A separate SQLite test creates a temporary database and imports the same sample mission twice to verify duplicate prevention.

Test missions are isolated from operational logs and maintenance history.

The tests generate AutoRoute_Validation_Report.csv, which should be retained as local evidence of the software revision actually executed.

### 15.1 Reference Test Results

Thirteen verification tests passed in an isolated reference environment using the uploaded fleet controllers, compact maintenance controller, substitutes for logging and health-history dependencies, and a real temporary SQLite database.

These reference results are not a substitute for running the tests on the final local project.

Graphical rendering and the complete persistence workflow were not independently verified in that isolated environment.

---

## 16. Reference Mission Results

The following controlled controller scenarios provide examples of simulated fleet operation.

They are reference runs, not measured physical warehouse performance and not verified readings from the author's current local mission files.

| Scenario | Ticks | Simulated Duration | Deliveries | Docked Robots | Services |
|---|---:|---:|---:|---:|---:|
| Normal mission | 319 | 38.28 s | 21/21 | 3/3 | 0 |
| Demonstration servicing and two injected faults | 378 | 45.36 s | 21/21 | 3/3 | 3 |
| Maintenance triggered by preloaded simulated wear | 406 | 48.72 s | 21/21 | 3/3 | 3 |

Example normal mission throughput:

    21 / (38.28 / 60)
    = 32.92 orders per simulated minute

The scenarios illustrate that servicing and faults can extend mission duration while selected missions still complete.

Because they use different starting conditions and interventions, these runs do not isolate the causal effect of a single fault or maintenance action.

No statistical confidence interval, physical productivity estimate or general fleet optimisation claim is drawn from these three runs.

---

## 17. Technical Limitations and Risk Considerations

The primary limitations include:

- Robot movement is discrete and does not model acceleration, braking, turning radius, localisation uncertainty or load stability.
- Shared-cell avoidance does not constitute a formal proof of collision freedom.
- Network delays and hardware interlocks are not modelled.
- Battery energy is represented by points rather than physical units.
- Wear and maintenance thresholds are uncalibrated assumptions.
- Sample-based fault analytics can miss brief events.
- Order reallocation does not include physical cargo handover.
- Database import depends on available, valid mission logs.
- The system has not been certified against industrial machinery or functional safety standards.

Consequently, AutoRoute Pro should be used for education and software experimentation, not industrial robot deployment.

---

## 18. Future Development

Future development opportunities include:

### Robotics Engineering

- Physical autonomous robot prototypes.
- Motor control and feedback.
- Hardware-in-the-loop tests.
- Continuous-space navigation.
- Computer vision.
- LiDAR and proximity sensing.

### Manufacturing Engineering

- Warehouse layout optimisation.
- Production line integration.
- Resource allocation.
- Larger configurable fleets.
- Systematic traffic congestion analysis.

### Reliability Engineering

- Measured vibration, current and temperature.
- Validated condition-monitoring models.
- Experimental failure data.
- Calibrated maintenance thresholds.

### Software and Systems Engineering

- Multi-robot traffic reservations.
- Systematic deadlock detection.
- Real sensor telemetry.
- Industrial communications.
- Automated regression testing.
- Continuous integration.

A larger validation programme could compare alternative routing strategies, fleet sizes, order arrival rates, charging policies and maintenance thresholds using repeatable experiments and statistical analysis.

---

## 19. Conclusion

AutoRoute Pro demonstrates the integration of autonomous navigation, energy-aware task allocation, simulated fault handling, maintenance scheduling, digital visualisation and engineering data analysis within a single warehouse software model.

The modular implementation and automated verification suite provide a structured foundation for future engineering investigation.

The project is particularly relevant to:

- Manufacturing automation.
- Robotics engineering.
- Systems integration.
- Software engineering.
- Reliability engineering.
- Maintenance engineering.
- Industrial data analytics.

Its main contribution is an integrated, testable educational prototype.

Real equipment performance and industrial safety would require substantially more modelling, physical validation and independent assessment.

---

## Appendix A — Reproducing the Demonstrations

Run the following commands separately as required:

    python fleet_pro.py

    python fleet_faults.py

    python fleet_maintenance.py --demo

    python -m streamlit run digital_twin.py

    python fleet_analytics.py

    python predictive_maintenance.py

    python fleet_database.py

    python test_autoroute.py

Retain the completed mission logs, generated Excel reports and validation CSV as portfolio evidence.

Use the actual installed dependency versions and local test outcomes when reporting reproducibility.

---

**End of Engineering Technical Report**

**Author: Katie Moore**
