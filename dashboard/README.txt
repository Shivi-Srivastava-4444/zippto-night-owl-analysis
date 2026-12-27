ZIPTO NIGHT OWL — Streamlit dashboard

1) Keep app.py and requirements.txt in your project root.
2) Create folders: data/processed and reports.
3) Copy these existing project outputs into the matching folders:
   data/processed/reconciled_orders.csv
   reports/night_contribution_margin_summary.csv
   reports/experiment_overall_summary.csv
   reports/experiment_weekly_lift.csv
4) Optional: reports/city_wise_analysis.csv
5) Install: python -m pip install -r requirements.txt
6) Run: streamlit run app.py
7) Deploy: push app.py, requirements.txt, and the required CSVs to a GitHub repository.
   On https://share.streamlit.io/ choose the repo, branch, and app.py, then Deploy.

Do not commit sensitive or restricted raw data. Check competition rules before publishing data publicly.
The layout follows the uploaded one-page Power BI PDF. Exact pixel-perfect rendering is not guaranteed;
Streamlit uses responsive web layout and Plotly charts.
