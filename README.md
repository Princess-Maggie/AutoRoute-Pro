
# AutoRoute Pro

**Autonomous Mobile Robot Fleet Management and Simulation-Based Digital Twin**

An engineering portfolio project by Katie Moore.

## Project Overview

AutoRoute Pro is a Python-based warehouse automation simulator designed to explore autonomous mobile robot (AMR) fleet management, intelligent pathfinding, inventory movement, charging, fault recovery and preventive maintenance.

The system operates three virtual robots within a 20 × 15 warehouse grid. It integrates a Pygame control centre, a Streamlit digital twin dashboard, CSV telemetry, Excel engineering reports and a SQLite operational database.

The project is an educational software simulation, not a controller for physical machinery.

## Engineering Objectives

- Transport inventory efficiently using three autonomous robots.
- Allocate orders according to priority, route distance and battery availability.
- Avoid warehouse obstacles and occupied robot positions.
- Manage charging and docking at dedicated stations.
- Detect and recover simulated robot faults.
- Estimate component wear and schedule maintenance.
- Record operational data for engineering analysis.
- Validate software behaviour through automated tests.

## System Specification

| Parameter | Specification |
| --- | --- |
| Warehouse grid | 20 × 15 cells |
| Fleet size | 3 AMRs |
| Initial orders | 15 |
| Scheduled arrivals | 6 |
| Total orders | 21 |
| Maximum payload | 10 kg per robot |
| Battery capacity | 160 simulated points |
| Energy per movement | 2 simulated points |
| Battery reserve | 12 simulated points |
| Charging stations | 3 dedicated stations |
| Maintenance bays | 3 dedicated bays |
| Simulated movement interval | 0.12 seconds |
| Delivery priorities | Urgent, High, Normal |

## Core Functionality

### Autonomous Fleet Navigation

A* pathfinding calculates routes through the warehouse grid. The fleet controller checks occupied positions, obstacles, battery requirements and restricted stations before moving robots.

### Inventory and Energy Management

Orders are assigned according to priority and available energy.

Robots collect and deliver inventory, recharge at their assigned chargers and return to their home stations after all scheduled orders have been completed.

### Fault Detection and Recovery

The operator can inject simulated motor or navigation faults.

Faulted robots temporarily stop moving. Uncollected orders can be released for reassignment, while collected cargo remains with its original robot.

### Reliability Engineering

Mission telemetry supports analysis of:

- Fleet availability
- Robot utilisation
- Downtime
- Mean Time to Repair (MTTR)
- Delivery throughput
- Energy consumption
- Workload distribution
- Charging sessions
- Operational reliability

### Predictive Maintenance

A configurable usage-based model estimates:

- Motor health
- Battery health
- Sensor health
- Overall component condition
- Maintenance urgency
- Estimated remaining usage before service

The weakest component determines maintenance urgency.

Automated servicing resets the simulated wear baseline.

### Automated Maintenance Scheduling

Robots requiring maintenance can:

1. Finish their current collected delivery.
2. Release uncollected inventory.
3. Travel to their dedicated maintenance bay.
4. Join the maintenance queue.
5. Undergo simulated component servicing.
6. Recharge their battery.
7. Return to operation.

### Digital Twin Dashboard

The Streamlit dashboard provides a live view of:

- Warehouse layout
- Robot positions
- Navigation routes
- Inventory management
- Battery levels
- Component health
- Fault notifications
- Maintenance queues
- Operational performance graphs

### SQLite Database

The database consolidates saved mission logs and maintenance history.

Database functionality includes:

- Mission records
- Historical robot telemetry
- Fault event records
- Maintenance history
- Inventory event records
- Duplicate import prevention
- SQL performance queries
- Historical performance visualisation

## Project Architecture

```mermaid
flowchart TD
    A[Fleet Controller] --> B[Fault Recovery]
    B --> C[Maintenance Controller]
    C --> D[Digital Twin Dashboard]
    A --> E[CSV Mission Logs]
    C --> E
    E --> F[Reliability Analytics]
    E --> G[Predictive Maintenance]
    E --> H[SQLite Database]
    G --> C
    F --> I[Excel Engineering Reports]
    G --> I
    H --> J[Database Dashboard]
    K[Automated Validation] --> C
    K --> H
```

## Project Files

| File | Purpose |
| --- | --- |
| fleet_pro.py | Core warehouse simulation |
| fleet_faults.py | Fault injection and recovery |
| fleet_maintenance.py | Automated maintenance scheduler |
| data_logger.py | CSV data logging |
| excel_dashboard.py | Excel performance reporting |
| fleet_analytics.py | Reliability and fleet analysis |
| predictive_maintenance.py | Component wear estimates |
| digital_twin.py | Live digital twin control centre |
| fleet_database.py | SQLite database integration |
| test_autoroute.py | Automated engineering validation |

## Technologies Used

- Python
- Pygame
- Streamlit
- Plotly
- Pandas
- OpenPyXL
- SQLite
- CSV
- JSON
- Mermaid
- Python unittest

## Installation

Create or activate a Python environment.

Install the required packages:

```bash
python -m pip install pygame-ce pandas openpyxl streamlit plotly
```

SQLite, CSV handling and unittest are included in Python's standard library.

The Streamlit version must support fragments for automatic dashboard refresh.

## Running the Project

### Warehouse Simulation

```bash
python fleet_pro.py
```

### Fault Simulator

```bash
python fleet_faults.py
```

### Maintenance Demonstration

```bash
python fleet_maintenance.py --demo
```

### Digital Twin

```bash
python -m streamlit run digital_twin.py
```

### Reliability Analytics

```bash
python fleet_analytics.py
```

### Predictive Maintenance

```bash
python predictive_maintenance.py
```

### SQLite Database

```bash
python fleet_database.py
```

### Database Dashboard

```bash
python -m streamlit run fleet_database.py --server.port 8505 -- --dashboard
```

If port 8505 is unavailable, choose another unused port.

Do not run multiple simulation controllers against the same project logs simultaneously.

## Engineering Validation

Run the automated test suite:

```bash
python test_autoroute.py
```

The testing system produces:

AutoRoute_Validation_Report.csv

| Test ID | Engineering Requirement |
| --- | --- |
| T01 | Initialise exactly three unique robots |
| T02 | Avoid warehouse obstacles |
| T03 | Prevent observed robot collisions |
| T04 | Maintain battery limits |
| T05 | Respect maximum payload |
| T06 | Prioritise urgent orders |
| T07 | Use dedicated charging stations |
| T08 | Immobilise faulted robots |
| T09 | Recover simulated faults automatically |
| T10 | Schedule and complete maintenance |
| T11 | Complete all 21 orders |
| T12 | Return all three robots to their docks |
| T13 | Prevent duplicate database imports |

Reference controller tests completed successfully in an isolated test environment using substitutes for logging and health-history dependencies.

The SQLite duplicate-import test used a real temporary database.

Local test results should be taken from the generated validation CSV.

## Engineering Skills Demonstrated

- Autonomous robotics and navigation
- Manufacturing automation
- Material handling
- Object-oriented programming
- Systems integration
- Reliability engineering
- Maintenance engineering
- Industrial data analytics
- Database design
- Engineering data visualisation
- Requirements verification
- Automated software testing

## Limitations

- All robots, warehouse movements, batteries and faults are simulated.
- Battery points are not physical energy units such as kWh.
- Component health and service thresholds are illustrative, not calibrated failure predictions.
- Fault recovery and emergency stops are simulated software features, not safety-rated industrial systems.
- Tests verify selected scenarios and do not establish collision freedom under every possible warehouse configuration.
- The SQLite importer processes missions with saved summaries rather than streaming unfinished missions.
- The digital twin represents a running software model, not actual physical equipment.

## Future Development Opportunities

- Hardware-in-the-loop robot integration
- Physical robot prototypes
- Real sensor telemetry
- Motor condition monitoring
- Computer vision integration
- Multi-robot traffic reservation
- Deadlock prevention
- Configurable warehouse layouts
- Scalable robot fleet sizes
- Calibrated condition-monitoring models
- Performance benchmarking
- Continuous integration
- Automated regression testing

## Author

**Katie Moore — Engineering Portfolio**

Project focus:

- Robotics Engineering
- Manufacturing Engineering
- Industrial Automation
- Software Engineering
- Industrial IoT
- Reliability Engineering

## Project Status

Functional simulation prototype with integrated fleet management, predictive maintenance, digital twin visualisation, database management and automated engineering validation.
