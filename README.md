# RentWise — Rental Property Intelligence Platform

A Python-first data engineering and analytics MVP that ingests rental listings, cleans and normalizes them, evaluates value-for-money within `(locality, bedrooms)` peer groups, and surfaces top deals in an interactive Streamlit dashboard.

## Quick Start (Windows PowerShell)

Unzip `RentWise.zip`, open PowerShell inside the `RentWise/` folder, and run:

```powershell
.\setup_and_run.ps1
```

If PowerShell blocks script execution, run once:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

Or run the steps manually:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m unittest discover -s tests -v
python -m src.pipeline
streamlit run app/dashboard.py
```

## Project Structure

- `data/raw/bengaluru_rentals_sample.csv` — Synthetic Bengaluru rental dataset (`source=sample_synthetic`) with realistic missing values, duplicates, and outliers.
- `src/data_ingestion.py` — CSV loader, schema validator, and landlord submission builder.
- `src/data_cleaning.py` — Deduplication, furnishing standardization, median imputation, and IQR outlier flagging.
- `src/feature_engineering.py` — `rent_per_sqft`, `deposit_months`, peer-group medians, and `rent_vs_peer_pct`.
- `src/scoring_engine.py` — Weighted 0–10 value score (35% rent, 30% rent/sq.ft., 15% area, 10% deposit, 10% furnishing) normalized within each `(locality, bedrooms)` peer group.
- `src/database.py` — SQLite persistence (`data/rentwise.db`).
- `app/dashboard.py` — Streamlit dashboard with filters, ranked deal cards, Plotly charts, CSV import, and a landlord listing submission form.
- `tests/test_pipeline.py` — Unit tests for the full pipeline.
