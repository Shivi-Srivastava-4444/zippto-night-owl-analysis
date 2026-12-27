# 🦉 Zippto Night Owl Analytics
### Evaluating the Business Impact of Midnight-to-4 AM Grocery Delivery

![Python](https://img.shields.io/badge/Python-3.10+-blue?logo=python)
![Pandas](https://img.shields.io/badge/Pandas-Data%20Analysis-150458?logo=pandas)
![Streamlit](https://img.shields.io/badge/Streamlit-Dashboard-FF4B4B?logo=streamlit)
![Status](https://img.shields.io/badge/Project-Completed-success)

## 📌 Project Overview

Zippto, a 10-minute grocery delivery platform, introduced a midnight-to-4 AM delivery service across four cities. To encourage adoption, the company randomly offered free delivery to 50% of eligible users.

However, the initiative raised an important business question:

**Is late-night delivery creating sustainable business value, or is it burning cash?**

This project analyzes 16 weeks of order data to evaluate the financial performance of late-night operations, understand customer behavior, and measure the impact of the free-delivery experiment.

The objective is to provide data-backed recommendations to help Zippto make informed decisions about the future of its Night Owl service.

## 🎯 Business Objectives

- Evaluate the overall performance of late-night delivery.
- Compare night and daytime order behavior.
- Analyze GMV, AOV, refunds, and contribution margins.
- Identify city-level differences in night-time profitability.
- Measure customer retention and repeat ordering.
- Evaluate the impact of free delivery using randomized experiment data.
- Determine whether the promotional effect sustains over time.
- Translate analytical findings into actionable business recommendations.

## 🗂️ Project Structure

```text
zippto-night-owl-analysis/
│
├── data/
│   ├── raw/
│   │   ├── orders.csv
│   │   ├── customers.csv
│   │   ├── stores.csv
│   │   ├── riders.csv
│   │   ├── experiment_assignment.csv
│   │   ├── cost_rider_by_hour.csv
│   │   └── cost_sheet.json
│   │
│   └── processed/
│       └── reconciled_orders.csv
│
├── notebooks/
│   ├── 01_data_cleaning.ipynb
│   ├── 02_reconciliation.ipynb
│   ├── 03_business_analysis.ipynb
│   └── 04_experiment_analysis.ipynb
│
├── dashboard/
│   ├── app.py
│   └── requirements.txt
│
├── reports/
│   ├── night_contribution_margin_summary.csv
│   ├── experiment_overall_summary.csv
│   ├── experiment_weekly_lift.csv
│   └── other_analysis_outputs
│
├── questions.md
├── README.md
└── .gitignore
```

## 🧹 Data Cleaning & Preparation

Before performing the analysis, the raw datasets were cleaned, standardized, and reconciled.

Key operations included:

- Identifying and removing duplicate records.
- Reconciling duplicate order IDs across different source systems.
- Standardizing city names.
- Converting timestamps into Indian Standard Time (IST).
- Handling refunded and cancelled orders.
- Identifying and excluding test orders.
- Validating order statuses and financial fields.
- Creating a reconciled dataset for downstream analysis.

### Reconciliation Summary

| Metric | Records |
|---|---:|
| Original records | 338,205 |
| Reconciled records | 335,647 |
| Records removed | 2,558 |
| Remaining duplicate IDs | 0 |

The final reconciled dataset contains **335,647 records**.

## 📊 Business Analysis

The project addresses the following business questions:

1. How many delivered orders remain after data cleaning?
2. Which city generates the highest net GMV after launch?
3. What percentage of post-launch orders occur during night hours?
4. How does Average Order Value (AOV) compare between night and daytime?
5. How does on-time delivery performance differ between night and daytime?
6. What is the contribution margin per order for night and daytime operations?
7. Which city has the most negative contribution margin per night order?
8. What percentage of night customers place repeat orders?
9. How do refund rates compare between night and daytime?
10. How many duplicate order records were removed?
11. How many raw records originally contained UTC timestamps?
12. Does free delivery increase night orders per assigned user?

## 💰 Contribution Margin Analysis

The financial analysis evaluates whether late-night operations are economically sustainable.

The contribution margin calculation considers:

- Net revenue after discounts and refunds.
- Delivery-related revenue.
- Rider costs.
- Packaging costs.
- Fixed night store operating costs.

Fixed store-night costs are allocated across enabled store-nights, including store-nights with zero orders.

This helps distinguish between increased order volume and actual profitability.

## 🧪 Experiment Analysis

A randomized experiment was conducted to understand the effect of free delivery on night-time ordering behavior.

| Group | Description |
|---|---|
| Treatment | Users offered free delivery |
| Control | Users without free delivery |

The analysis includes:

- Night orders per assigned user.
- Treatment versus control comparison.
- Percentage lift in night ordering.
- Customer-level analysis, including users with zero night orders.
- Weekly treatment-effect trends.
- Welch's t-test.
- 95% confidence intervals.
- OLS regression with customer-clustered standard errors.
- Treatment-by-week interaction analysis.

The weekly analysis helps evaluate whether the promotional effect remains consistent or declines over time.

## 📈 Interactive Dashboard

The project includes an interactive Streamlit dashboard designed to communicate the findings through business-focused visualizations.

Dashboard metrics and features include:

- Total orders and delivered orders.
- Delivered GMV and unique customers.
- Night versus daytime performance.
- City-wise business performance.
- Contribution margin analysis.
- Refund and repeat-order analysis.
- Experiment performance and weekly lift.
- Interactive filters for exploring the data.

**Live Dashboard:** [Add your deployed Streamlit URL here]

## 🛠️ Technology Stack

| Technology | Purpose |
|---|---|
| Python | Data processing and analysis |
| Pandas | Data cleaning and manipulation |
| NumPy | Numerical calculations |
| Matplotlib / Seaborn | Data visualization |
| SciPy | Statistical hypothesis testing |
| Statsmodels | Regression and experiment analysis |
| Jupyter Notebook | Exploratory analysis |
| Streamlit | Interactive dashboard |
| Git & GitHub | Version control and project management |

## 🚀 How to Run the Project

### 1. Clone the repository

```bash
git clone https://github.com/YOUR-USERNAME/zippto-night-owl-analysis.git
```

### 2. Navigate to the project directory

```bash
cd zippto-night-owl-analysis
```

### 3. Create a virtual environment

```bash
python -m venv .venv
```

### 4. Activate the environment

**Windows:**

```powershell
.venv\Scripts\activate
```

### 5. Install dependencies

```bash
pip install -r dashboard/requirements.txt
```

### 6. Run the Streamlit dashboard

```bash
streamlit run dashboard/app.py
```

The dashboard will open locally at:

`http://localhost:8501`

## 📁 Analysis Workflow

```text
Raw Datasets
     ↓
Data Cleaning & Validation
     ↓
Duplicate Reconciliation
     ↓
Processed Dataset
     ↓
Exploratory Data Analysis
     ↓
Business & Unit Economics Analysis
     ↓
Randomized Experiment Evaluation
     ↓
Statistical Testing & Regression
     ↓
Interactive Streamlit Dashboard
     ↓
Business Insights & Recommendations
```

## 💡 Key Takeaway

The central objective of this project is not simply to determine whether night-time orders are increasing.

It is to understand whether those orders generate sustainable economic value, whether customers develop repeat-order habits, and whether promotional incentives create lasting behavioral changes.

**More orders do not necessarily mean more profit. Data-driven decisions must consider both growth and unit economics.**

---

## 👩‍💻 Author

**Shivi Srivastava**

Data Analytics | Python | Business Intelligence | Statistical Analysis

---

*This project was developed as part of a data analytics competition focused on business problem-solving, experimentation, and data-driven decision-making.*
