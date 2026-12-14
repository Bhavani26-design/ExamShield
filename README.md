# ExamShield – Intelligent Examination Seating Allocation and Conflict Minimization System

ExamShield is a local web application for maintaining student and examination-room records, generating seating allocations, viewing room-wise seating charts, and exporting allocation reports.

## Features
- Student registry with register number, name and course.
- Exam room configuration using row and column capacity.
- Date/session-based seating allocation.
- Greedy conflict-minimization heuristic: interleaves course lists and selects seats that reduce nearby students from the same course.
- Room-wise visual seating plan.
- CSV export for generated seating plans.
- Demo data loader.

## Requirements
- Python 3.9 or later
- pip

## Run on Windows (PowerShell)
```powershell
cd ExamShield
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python app.py
```
Open the local address printed in the terminal (normally http://127.0.0.1:5000).

## First-time demo
1. Open the dashboard.
2. Click **Load demo data**.
3. Open **Allocation**, choose date and session, and click **Run intelligent allocation**.
4. Open the generated plan to view seats or export CSV.

## Allocation logic
Students are grouped by course and interleaved to avoid a simple course-by-course ordering. For each seat, the allocator chooses the available position with the lowest penalty for same-course students in adjacent or nearby seats. This is a heuristic, not a mathematical proof of globally optimal allocation.

## Database
SQLite database `examshield.db` is created automatically in the project folder when the application starts. Keep this file to retain records. Delete it only if you want to reset the local demo database.

## Notes
This is an academic prototype. It does not include authentication, institutional integration, or production-grade concurrent access controls. Validate allocations with examination-office rules before real use.
