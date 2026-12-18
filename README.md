# SmartTurn

A Python-based airport turnaround scheduling simulator that coordinates multiple aircraft, ground crews, and limited resources to minimise departure delays.

Minute 0 = 10:00. Pure Python standard library only. No external packages required.

## What it does
* Schedules aircraft turnaround activities based on task dependencies.
* Runs independent ground operations simultaneously.
* Prioritises aircraft with the least remaining time before their deadlines.
* Manages limited fuel truck availability.
* Dynamically adjusts selected tasks when an aircraft falls behind schedule.
* Handles late arrivals and unexpected baggage issues.
* Displays a supervisor board with RED / YELLOW / GREEN status indicators.

## Files (read in this order)

| File | What it does |
|---|---|
| `smartturn_simple.py` | Main scheduling engine, aircraft model, and turnaround simulation |
| `dashboard.py` | Supervisor dashboard for monitoring aircraft operations |
| `test_smartturn.py` | Automated tests for scheduling, dependencies, deadlines, and fuel truck limits |

## Run

Clone the repository and navigate into the project directory:

```bash
git clone [https://github.com/AkeFPU/SmartTurn.git](https://github.com/AkeFPU/SmartTurn.git)
cd SmartTurn

#web UI
python3 dashboard.py

#scenarios
python3 smartturn_simple.py baseline
python3 smartturn_simple.py late6
python3 smartturn_simple.py late15
python3 smartturn_simple.py two_trucks
