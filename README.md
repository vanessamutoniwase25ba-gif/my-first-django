# Banking Business Analytics Web Dashboard (Django)

A full-featured Django Business Analytics dashboard built for the **Banking Customer & Business Analytics Case Study**.

## Color System
- **Primary Brand Blue:** `#034EA2`
- **Page Surface Background:** `#F4F5F8`
- **Deep Midnight Navy:** `#011B39`

## Implemented Modules
1. **Executive Overview (`/`)**: Top-level KPIs (Customers, Total Deposits, Avg Balance/Customer, Transactions, Digital Adoption %, Loan Outstanding, NPL Ratio), segment balance vs. loan charts, monthly digital vs. traditional trend, regional breakdown, channel mix, loan status distribution, and the 5-segment summary matrix.
2. **Customers & Segments (`/customers/`)**: Age group distribution, tenure cohorts, gender split, 12-branch footprint, full 5-segment comparison matrix, and searchable customer directory.
3. **Accounts & Deposits (`/accounts/`)**: Customer count share vs. deposit value share, Savings/Current/Fixed Deposit balances, Active vs. Dormant tracking, multi-account **Top 10 Customers** leaderboard, and searchable account ledger.
4. **Transactions & Digital (`/transactions/`)**: Monthly transaction volume & digital adoption % (Jan–Sep 2026), Digital (`Mobile + Internet`) vs. Traditional channels, transaction types, and searchable transaction ledger.
5. **Loans & Credit Risk (`/loans/`)**: Portfolio status breakdown (`Performing`, `Watch`, `Non-Performing`), NPL ratio by segment, loan type, and region, Top 15 Watch/Non-Performing recovery queue, and over-principal loan flags.
6. **Quality, Insights & Q&A (`/insights/`)**: Business Analytics explanation, 5 banking business questions, automated Raw vs. Clean Data Quality Audit, 5 structured recommendations (*Finding → Evidence → Business Meaning → Recommendation*), and Presentation Q&A prep.
7. **Global Cross-Filters & Export**: Filter every page simultaneously by `Segment`, `Region`, `Gender`, `Account Type`, `Channel`, and `Loan Status`, or export the filtered segment matrix via `/export/segments.csv`.

## Quick Start
```powershell
cd C:\Users\Vanes\.gemini\antigravity\scratch\banking_dashboard
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py import_banking_data
.\.venv\Scripts\python.exe manage.py runserver
```
Then open `http://127.0.0.1:8000/`.
