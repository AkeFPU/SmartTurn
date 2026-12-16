# SmartTurn (Simple Version)

Minute `0` = `10:00`. Pure Python standard library only.

## Files
- `smartturn_simple.py` — Main ~110-line simulation to present live (`JOBS` DAG, `Plane`, `run()`, 4 scenarios).
- `compare_simple.py` — Compares `FCFS`, `EDF`, and `SmartTurn` across all 4 scenarios and prints a worst-first Supervisor Board (`RED / YELLOW / GREEN`).
- `test_smartturn.py` — Automated `unittest` checks for critical-path math, `6m`/`15m` late scenarios, job precedence, and fuel-truck limits.

## Run
```bash
python3 smartturn_simple.py              # default: late6 (C lands 6 min late)
python3 smartturn_simple.py baseline     # all planes on schedule (F has no-show bag)
python3 smartturn_simple.py late15       # C lands 15 min late -> cannot be rescued (LATE by 8)
python3 smartturn_simple.py two_trucks   # C lands 6 min late with only 2 fuel trucks

python3 compare_simple.py                # compare FCFS vs EDF vs SmartTurn + Supervisor Board at min 10
python3 -m unittest -v test_smartturn.py # run all 4 tests
```
