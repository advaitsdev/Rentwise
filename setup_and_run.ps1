$ErrorActionPreference = "Stop"

Write-Host "=== RentWise Automated Setup ===" -ForegroundColor Cyan

if (-not (Test-Path ".\venv")) {
    Write-Host "Creating Python virtual environment..."
    python -m venv venv
}

Write-Host "Activating virtual environment..."
.\venv\Scripts\Activate.ps1

Write-Host "Installing dependencies..."
python -m pip install --upgrade pip
pip install -r requirements.txt

Write-Host "Running unit tests..."
python -m unittest discover -s tests -v

Write-Host "Running data pipeline..."
python -m src.pipeline

Write-Host "Launching RentWise Streamlit dashboard..." -ForegroundColor Green
streamlit run app/dashboard.py
