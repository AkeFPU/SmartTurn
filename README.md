# SmartTurn

A Python-based airport turnaround scheduling simulator that coordinates multiple aircraft, ground crews and limited resources to minimise departure delays.

**Minute `0` = 10:00.** Pure Python standard library only. No external packages required.

## What it does

- Schedules aircraft turnaround activities based on task dependencies.
- Runs independent ground operations simultaneously.
- Prioritises aircraft with the least remaining time before their deadlines.
- Manages limited fuel truck availability.
- Dynamically adjusts selected tasks when an aircraft falls behind schedule.
- Handles late arrivals and unexpected baggage issues.
- Displays a supervisor board with RED / YELLOW / GREEN status indicators.

## Files (read in this order)

| **File** | **What it does** |
|---|---|
| `smartturn_simple.py` | Main scheduling engine, aircraft model and turnaround simulation |
| `compare_simple.py` | Compares FCFS, EDF and SmartTurn scheduling strategies |
| `dashboard.py` | Supervisor dashboard for monitoring aircraft operations |
| `test_smartturn.py` | Automated tests for scheduling, dependencies, deadlines and fuel truck limits |

## Run

Navigate to the project directory:

```bash
cd ~/smart-turn
```

### 1. Launch the Dashboard

```bash
python3 dashboard.py
```

### 2. Run the Demo Scenarios

```bash
python3 smartturn_simple.py baseline
python3 smartturn_simple.py late6
python3 smartturn_simple.py late15
python3 smartturn_simple.py two_trucks
```

- **Baseline:** All aircraft arrive on schedule.
- **Late 6:** Simulates a 6-minute arrival delay.
- **Late 15:** Simulates a 15-minute arrival delay.
- **Two Trucks:** Simulates limited fuel truck availability.

### 3. Compare Scheduling Strategies

Compare FCFS, EDF and SmartTurn, along with the Supervisor Board.

```bash
python3 compare_simple.py 10
```

Displays the operational status at minute 10 (10:10).

```bash
python3 compare_simple.py 29
```

Displays the operational status at minute 29, including Flight F's no-show baggage scenario.

**Scheduling strategies:**

- FCFS (First Come, First Served)
- EDF (Earliest Deadline First)
- SmartTurn (Least Slack First)

### 4. Run Automated Tests

```bash
python3 -m unittest -v test_smartturn.py
```

Runs all four automated tests.

## Core Concepts

- Directed Acyclic Graphs (DAGs) and task dependencies.
- Resource-constrained scheduling.
- Critical path estimation and deadline management.
- Dynamic replanning.
- Priority-based scheduling.
- Resource allocation.
- Automated testing.
