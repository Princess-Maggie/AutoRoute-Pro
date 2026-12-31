
# AutoRoute Pro — Verification and Validation

**Author:** Katie Moore  
**Software revision:** 0.12.0  
**Document revision:** 1.0  
**Classification:** Educational Engineering Simulation Verification

---

## 1. Purpose

This document defines the selected engineering requirements, test procedures, expected outcomes and acceptance criteria for AutoRoute Pro.

It provides traceability between the functional requirements in Engineering_Report.md and the automated tests implemented in test_autoroute.py.

The purpose is to verify the behaviour of the software simulation under defined test conditions.

It is not industrial safety certification or validation of a physical robot fleet.

---

## 2. Testing Objectives

The testing programme aims to verify:

- Correct autonomous robot initialisation.
- Obstacle and collision avoidance.
- Battery management.
- Payload restrictions.
- Priority-based delivery allocation.
- Dedicated charging station management.
- Fault immobilisation and recovery.
- Automated maintenance scheduling.
- Mission completion.
- Final robot docking.
- Database integrity.
- Software stability under selected operating conditions.

---

## 3. Test Environment

| Parameter | Specification |
|---|---|
| Testing framework | Python unittest |
| Warehouse grid | 20 × 15 cells |
| Fleet size | 3 simulated AMRs |
| Workload | 21 scheduled deliveries |
| Maximum payload | 10 kg per robot |
| Battery range | 0–160 simulated points |
| Test mission timeout | 2,000 simulation ticks |
| Maintenance scenario | Demonstration servicing |
| Database scenario | Temporary SQLite database |

The test harness uses an isolated controller and substitutes for saved wear-history access.

No operational mission logs or databases should be altered by the automated tests.

The validation report itself is written to the project folder.

Record the actual local Python version, operating system, dependency versions and date of testing alongside the results.

---

## 4. Test Execution

Run the following command from the AutoRoute project directory:

    python test_autoroute.py

The test program generates:

    AutoRoute_Validation_Report.csv

The CSV records:

- Test identifier.
- Test result.
- Failure details, where applicable.

A non-zero exit status indicates an unsuccessful run.

If a failure occurs during initialisation, some individual tests may not execute. Inspect the terminal output as well as the CSV.

---

## 5. Engineering Test Procedures

### T01 — Robot Initialisation

**Requirement:** FR01

**Objective:**

Verify that the fleet contains exactly three individually identified robots.

**Procedure:**

1. Initialise the FleetController.
2. Count the robots.
3. Check that the robot identifiers are unique.

**Acceptance criteria:**

- Exactly three robots.
- Three unique robot identifiers.

---

### T02 — Obstacle Avoidance

**Requirement:** FR02

**Objective:**

Verify that robots do not enter static warehouse obstacles.

**Procedure:**

1. Execute the demonstration mission.
2. Record robot movement histories.
3. Compare visited cells against the warehouse boundaries and obstacle locations.

**Acceptance criteria:**

- No robot visits an obstacle cell.
- No robot visits a cell outside the warehouse.

---

### T03 — Robot Collision Avoidance

**Requirement:** FR03

**Objective:**

Verify that two robots are not observed occupying the same warehouse cell.

**Procedure:**

1. Execute a complete demonstration mission.
2. Observe robot positions after each movement.
3. Observe robot positions after every simulation tick.
4. Record shared-cell occupancy.

**Acceptance criteria:**

- Zero observed shared-cell collisions.

---

### T04 — Battery Management

**Requirement:** FR04

**Objective:**

Verify that the simulated battery remains within the permitted operating range.

**Procedure:**

1. Execute the simulation.
2. Record sampled battery levels.
3. Compare each reading against the minimum and maximum battery limits.

**Acceptance criteria:**

- Battery points remain at or above zero.
- Battery points remain at or below 160.

---

### T05 — Payload Limits

**Requirement:** FR05

**Objective:**

Verify that robots respect their maximum payload capacity.

**Procedure:**

1. Monitor sampled cargo weights.
2. Create an order exceeding the 10 kg maximum.
3. Attempt to assign the overweight order.

**Acceptance criteria:**

- Sampled cargo weights do not exceed 10 kg.
- Overweight orders are not assigned.
- The overweight order remains pending.

---

### T06 — Priority Allocation

**Requirement:** FR06

**Objective:**

Verify that urgent inventory receives preference over normal inventory when both assignments have equal feasible routes and payloads.

**Procedure:**

1. Create a normal-priority order.
2. Create an urgent-priority order with identical route and payload requirements.
3. Execute the assignment algorithm.

**Acceptance criteria:**

- The urgent order receives allocation first.
- The normal order remains pending.

---

### T07 — Dedicated Charging Stations

**Requirement:** FR07

**Objective:**

Verify the dedicated charger configuration and observed charger usage.

**Procedure:**

1. Initialise the fleet.
2. Identify each robot's assigned charger.
3. Verify that every charger is one cell from its respective home.
4. Verify that other robots' chargers are reserved.
5. Inspect charging sessions and movement histories.

**Acceptance criteria:**

- Three unique charging stations exist.
- Each charger is adjacent to its assigned robot's home.
- Robots visit their assigned chargers.
- Charging sessions are recorded.

---

### T08 — Fault Immobilisation

**Requirement:** FR08

**Objective:**

Verify that a faulted robot temporarily stops moving.

**Procedure:**

1. Select an available robot.
2. Inject a motor fault.
3. Record the robot's current position.
4. Advance the simulation for a short interval before automatic recovery.

**Acceptance criteria:**

- The robot does not change position during the observation interval.
- The fault remains active during that interval.

---

### T09 — Automatic Fault Recovery

**Requirement:** FR09

**Objective:**

Verify that simulated faults recover automatically.

**Procedure:**

1. Inject a navigation fault.
2. Advance the simulation through the configured recovery interval.
3. Inspect the active fault list.
4. Inspect the recovery counter.

**Acceptance criteria:**

- The fault clears automatically.
- The recovered-fault counter increases by one.

---

### T10 — Automated Maintenance

**Requirement:** FR10

**Objective:**

Verify the demonstration maintenance scheduling process.

**Procedure:**

1. Enable demonstration servicing.
2. Execute a warehouse mission.
3. Inspect maintenance bay visits.
4. Inspect completed service counters.
5. Inspect pending maintenance records.

**Acceptance criteria:**

- Every robot visits its maintenance bay.
- Every robot completes at least one service.
- Maintenance records are generated.
- The maintenance queue clears.
- No robot retains an active service reservation at mission completion.

---

### T11 — Mission Completion

**Requirement:** FR11

**Objective:**

Verify that all scheduled inventory orders are completed.

**Procedure:**

1. Execute the test mission.
2. Inspect the number of completed orders.
3. Inspect the future order queue.
4. Inspect the terminal mission status.

**Acceptance criteria:**

- All 21 orders are delivered.
- No scheduled arrivals remain.
- The status indicates Mission completed.

---

### T12 — Final Docking

**Requirement:** FR12

**Objective:**

Verify that all robots return to their assigned home stations after completing the mission.

**Procedure:**

1. Complete all warehouse deliveries.
2. Allow the final charging and docking sequence to finish.
3. Inspect the final robot positions and statuses.

**Acceptance criteria:**

- Three robots are docked.
- Each robot occupies its assigned home cell.
- Each robot has Docked status.

---

### T13 — Database Integrity

**Requirement:** FR13

**Objective:**

Verify that importing unchanged mission logs does not create duplicate database records.

**Procedure:**

1. Create a temporary SQLite database.
2. Create synthetic mission, telemetry and event records.
3. Import the records.
4. Import the same records again.
5. Inspect database table counts.

**Acceptance criteria:**

- The first import updates one mission.
- The second import updates zero missions.
- Each tested table contains one fixture record.
- No duplicate records are created.

---

## 6. Requirements Traceability Matrix

| Requirement | Test ID | Reference Result |
|---|---|---|
| FR01 | T01 | PASS |
| FR02 | T02 | PASS |
| FR03 | T03 | PASS |
| FR04 | T04 | PASS |
| FR05 | T05 | PASS |
| FR06 | T06 | PASS |
| FR07 | T07 | PASS |
| FR08 | T08 | PASS |
| FR09 | T09 | PASS |
| FR10 | T10 | PASS |
| FR11 | T11 | PASS |
| FR12 | T12 | PASS |
| FR13 | T13 | PASS |

### Reference Summary

| Metric | Result |
|---|---:|
| Total tests | 13 |
| Passed | 13 |
| Failed | 0 |
| Errors | 0 |
| Skipped | 0 |
| Reference pass rate | 100% |

These results were obtained using the uploaded fleet controllers and compact maintenance controller with isolated logging and health-history substitutes.

The database test used a real temporary SQLite database.

This reference result is not a record of the author's current local environment.

### 6.1 Local Environment Results

| Field | Local Result |
|---|---|
| Test date | To be recorded |
| Python version | To be recorded |
| Passed tests | From local validation CSV |
| Failed tests | From local validation CSV |
| Errors | From local validation CSV |
| Skipped | From local validation CSV |
| Overall acceptance | Pending review of local results |

Attach the actual generated CSV rather than copying the reference results as local evidence.

---

## 7. Manual System Acceptance Tests

These checks supplement the automated test suite.

| Test ID | Manual Test | Expected Result | Local Result |
|---|---|---|---|
| M01 | Launch Pygame | Interface displays three robots | Not recorded |
| M02 | Launch Digital Twin | Live simulation and indicators update | Not recorded |
| M03 | Pause and resume | Simulation pauses and continues correctly | Not recorded |
| M04 | Emergency stop | Motion stops; release alone does not resume motion | Not recorded |
| M05 | Fault injection | Fault and recovery appear correctly | Not recorded |
| M06 | Demonstration maintenance | Robots service, charge and return to operation or docking | Not recorded |
| M07 | Complete a logged mission | CSV files are generated | Not recorded |
| M08 | Generate Excel reports | Reports open and values reconcile to the logs | Not recorded |
| M09 | Refresh database | No duplicate historical records | Not recorded |
| M10 | Restart after servicing | Maintenance history and service baseline are retained | Not recorded |

A final docked battery of 98.75% is expected when a robot moves one cell home after charging to 100%.

---

## 8. Failure Analysis and Corrective Action

If a test fails:

1. Record the test identifier.
2. Record the software version, inputs and failure message.
3. Preserve relevant logs and screenshots.
4. Identify the affected engineering requirement.
5. Reproduce the failure.
6. Implement a targeted correction.
7. Rerun the failed test.
8. Execute the entire test suite.
9. Update the issue and validation documentation.

Do not change a test's expected result merely to obtain a pass.

Update acceptance criteria only when the engineering requirement has been deliberately revised, and retain the reasoning.

---

## 9. Final Acceptance Criteria

The selected automated requirements are accepted when:

- All 13 tests execute successfully.
- No test failures are recorded.
- No test errors are recorded.
- No tests are skipped.

For whole-application acceptance, all manual checks must additionally pass in the local environment, with actual reports and logs retained as evidence.

A passing software test suite does not establish physical safety, production readiness or regulatory compliance.

---

## 10. Testing Limitations

- The suite covers selected scenarios, not every possible order arrival or route conflict.
- Collision observations use discrete simulated cell occupancy, not continuous vehicle dynamics.
- Battery and payload values are model parameters rather than measured hardware signals.
- T06 verifies priority preference for an equal feasible route, not every possible allocation situation.
- T07 checks charger configuration and observed charger visits, not a physical charging circuit.
- T10 uses forced demonstration servicing; it does not independently validate wear-model thresholds or real predictive maintenance.
- The automated suite does not exercise graphical rendering, Excel formatting or the complete real persistence workflow.
- T13 uses synthetic fixture logs, not every possible real-world data corruption scenario.

---

## 11. Regression Testing

Repeat the entire automated test suite whenever changes are made to:

- Navigation.
- Task allocation.
- Battery management.
- Fault recovery.
- Maintenance scheduling.
- Mission logging.
- Database integration.

Repeat the affected manual acceptance checks after interface or reporting changes.

Retain the latest validation report with the tested software version and dependency versions.

---

## 12. Conclusion

The verification strategy establishes a traceable relationship between selected engineering requirements and executable software tests.

It provides a repeatable foundation for detecting regressions and assessing whether the simulated fleet satisfies its specified operating behaviours.

The results support the evaluation of an educational engineering prototype.

They do not replace physical testing, industrial safety assessment or independent validation.

---

**End of Engineering Verification and Validation Document**

**Author: Katie Moore**
