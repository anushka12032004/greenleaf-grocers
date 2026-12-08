@echo off
REM Creates a git history with meaningful commits and pushes to GitHub.
REM 1) Create an EMPTY repo on github.com (no README).  2) Edit REPO_URL below.  3) Double-click this file.
set REPO_URL=https://github.com/anushka12032004/greenleaf-grocers.git

git --version >nul 2>&1 || (echo Git is not installed. Install it from https://git-scm.com/download/win and run this file again. & pause & exit /b 1)
if exist .git (echo A git repo already exists here. Delete the .git folder to start over. & pause & exit /b 1)

git init -b main
git add database.py utils.py requirements.txt .gitignore
git commit -m "Add database schema (users, suppliers, products, sales, sale_items) and validation helpers"
git add models.py
git commit -m "Add business logic: users, product CRUD, CSV import/export, billing with automatic stock deduction"
git add seed_data.py
git commit -m "Add seed script: 56 products, 650 sales over 180 days, demo users"
git add reports.py
git commit -m "Add pandas reports: revenue, top products, category share, slow movers, alerts, KPIs, 7-day forecast"
git add app.py routes.py templates static sample_products.csv
git commit -m "Add Flask app: login with roles, products, billing, bills (PDF/CSV), reports with charts"
git add tests pytest.ini
git commit -m "Add 26 pytest tests for login, billing, stock deduction, validation, reports"
git add README.md docs Dockerfile render.yaml push_to_github.bat
git commit -m "Add README with screenshots, ER diagram, test report and deployment files"
git remote add origin %REPO_URL%
git push -u origin main
pause
