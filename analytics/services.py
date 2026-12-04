from dataclasses import dataclass
from typing import Any

from django.db.models import Avg, Count, Max, Min, Q, QuerySet, Sum

from .models import Account, Branch, Customer, DataQualityAudit, Loan, Transaction

SEGMENT_ORDER = [
    "Retail",
    "SME",
    "Corporate",
    "Agribusiness",
    "Institutional Banking",
]

REGION_ORDER = ["Kigali", "Southern", "Western", "Northern", "Eastern"]
AGE_GROUP_ORDER = ["18-25", "26-35", "36-45", "46-55", "56+"]
CHANNEL_ORDER = ["Mobile", "Internet", "Branch", "ATM", "POS", "Agent", "Unknown"]
LOAN_STATUS_ORDER = ["Performing", "Watch", "Non-Performing"]


@dataclass(frozen=True)
class DashboardFilters:
    """Global dashboard filter state parsed from query parameters."""

    segment: str = ""
    region: str = ""
    gender: str = ""
    account_type: str = ""
    channel: str = ""
    loan_status: str = ""

    @classmethod
    def from_request(cls, request) -> "DashboardFilters":
        return cls(
            segment=request.GET.get("segment", "").strip(),
            region=request.GET.get("region", "").strip(),
            gender=request.GET.get("gender", "").strip(),
            account_type=request.GET.get("account_type", "").strip(),
            channel=request.GET.get("channel", "").strip(),
            loan_status=request.GET.get("loan_status", "").strip(),
        )

    @property
    def is_active(self) -> bool:
        return any(
            [
                self.segment,
                self.region,
                self.gender,
                self.account_type,
                self.channel,
                self.loan_status,
            ]
        )

    def as_dict(self) -> dict[str, str]:
        return {
            "segment": self.segment,
            "region": self.region,
            "gender": self.gender,
            "account_type": self.account_type,
            "channel": self.channel,
            "loan_status": self.loan_status,
        }


def get_filter_options() -> dict[str, list[str]]:
    """Return ordered dropdown values for global dashboard filters."""
    return {
        "segments": SEGMENT_ORDER,
        "regions": REGION_ORDER,
        "genders": ["Female", "Male"],
        "account_types": ["Savings", "Current", "Fixed Deposit"],
        "channels": CHANNEL_ORDER,
        "loan_statuses": LOAN_STATUS_ORDER,
    }


def _apply_common_customer_cross_filters(
    qs: QuerySet,
    filters: DashboardFilters,
    *,
    apply_account_type: bool = True,
    apply_channel: bool = True,
    apply_loan_status: bool = True,
    customer_field: str = "customer_id",
) -> QuerySet:
    """Apply cross-table filters via customer_id subqueries so aggregations never double-count."""
    if filters.segment:
        qs = qs.filter(segment=filters.segment)
    if filters.region:
        qs = qs.filter(region=filters.region)
    if filters.gender:
        qs = qs.filter(gender=filters.gender)

    if apply_account_type and filters.account_type:
        acct_cust_ids = Account.objects.filter(account_type=filters.account_type).values("customer_id")
        qs = qs.filter(**{f"{customer_field}__in": acct_cust_ids})

    if apply_channel and filters.channel:
        txn_cust_ids = Transaction.objects.filter(channel=filters.channel).values("customer_id")
        qs = qs.filter(**{f"{customer_field}__in": txn_cust_ids})

    if apply_loan_status and filters.loan_status:
        loan_cust_ids = Loan.objects.filter(loan_status=filters.loan_status).values("customer_id")
        qs = qs.filter(**{f"{customer_field}__in": loan_cust_ids})

    return qs


def filtered_querysets(
    filters: DashboardFilters,
) -> tuple[QuerySet[Customer], QuerySet[Account], QuerySet[Transaction], QuerySet[Loan]]:
    """Return filtered Customer, Account, Transaction, and Loan querysets."""
    customers = _apply_common_customer_cross_filters(
        Customer.objects.all(), filters, customer_field="customer_id"
    )

    accounts = _apply_common_customer_cross_filters(
        Account.objects.all(), filters, apply_account_type=False
    )
    if filters.account_type:
        accounts = accounts.filter(account_type=filters.account_type)

    transactions = _apply_common_customer_cross_filters(
        Transaction.objects.all(), filters, apply_channel=False
    )
    if filters.channel:
        transactions = transactions.filter(channel=filters.channel)

    loans = _apply_common_customer_cross_filters(
        Loan.objects.all(), filters, apply_loan_status=False
    )
    if filters.loan_status:
        loans = loans.filter(loan_status=filters.loan_status)

    return customers, accounts, transactions, loans


def _pct(part: float, total: float) -> float:
    return round((part / total) * 100.0, 1) if total else 0.0


def build_kpis(
    customers: QuerySet[Customer],
    accounts: QuerySet[Account],
    transactions: QuerySet[Transaction],
    loans: QuerySet[Loan],
) -> dict[str, Any]:
    """Compute top-level KPI metrics for the active filter scope."""
    customer_count = customers.count()
    cust_agg = customers.aggregate(avg_age=Avg("age"), avg_tenure=Avg("tenure_years"))

    acct_agg = accounts.aggregate(
        account_count=Count("account_id"),
        total_balance=Sum("balance"),
        avg_account_balance=Avg("balance"),
        active_accounts=Count("account_id", filter=Q(account_status="Active")),
        dormant_accounts=Count("account_id", filter=Q(account_status="Dormant")),
    )
    total_balance = float(acct_agg["total_balance"] or 0.0)
    avg_balance_per_customer = total_balance / customer_count if customer_count else 0.0

    txn_agg = transactions.aggregate(
        txn_count=Count("transaction_id"),
        txn_value=Sum("amount"),
        avg_txn_amount=Avg("amount"),
        digital_count=Count("transaction_id", filter=Q(is_digital=True)),
        digital_value=Sum("amount", filter=Q(is_digital=True)),
    )
    txn_count = int(txn_agg["txn_count"] or 0)
    txn_value = float(txn_agg["txn_value"] or 0.0)
    digital_count = int(txn_agg["digital_count"] or 0)
    digital_value = float(txn_agg["digital_value"] or 0.0)

    loan_agg = loans.aggregate(
        loan_count=Count("loan_id"),
        borrowers=Count("customer_id", distinct=True),
        total_loan_amount=Sum("loan_amount"),
        total_outstanding=Sum("outstanding_balance"),
        avg_loan_size=Avg("loan_amount"),
        npl_outstanding=Sum("outstanding_balance", filter=Q(loan_status="Non-Performing")),
        watch_outstanding=Sum("outstanding_balance", filter=Q(loan_status="Watch")),
        performing_outstanding=Sum("outstanding_balance", filter=Q(loan_status="Performing")),
    )
    total_outstanding = float(loan_agg["total_outstanding"] or 0.0)
    npl_outstanding = float(loan_agg["npl_outstanding"] or 0.0)
    watch_outstanding = float(loan_agg["watch_outstanding"] or 0.0)
    performing_outstanding = float(loan_agg["performing_outstanding"] or 0.0)

    return {
        "customer_count": customer_count,
        "avg_age": round(float(cust_agg["avg_age"] or 0.0), 1),
        "avg_tenure": round(float(cust_agg["avg_tenure"] or 0.0), 2),
        "account_count": int(acct_agg["account_count"] or 0),
        "active_accounts": int(acct_agg["active_accounts"] or 0),
        "dormant_accounts": int(acct_agg["dormant_accounts"] or 0),
        "dormant_pct": _pct(acct_agg["dormant_accounts"] or 0, acct_agg["account_count"] or 0),
        "total_balance": total_balance,
        "avg_balance_per_customer": avg_balance_per_customer,
        "avg_account_balance": float(acct_agg["avg_account_balance"] or 0.0),
        "txn_count": txn_count,
        "txn_value": txn_value,
        "avg_txn_amount": float(txn_agg["avg_txn_amount"] or 0.0),
        "digital_count": digital_count,
        "digital_value": digital_value,
        "digital_adoption_pct": _pct(digital_count, txn_count),
        "digital_value_pct": _pct(digital_value, txn_value),
        "loan_count": int(loan_agg["loan_count"] or 0),
        "borrowers": int(loan_agg["borrowers"] or 0),
        "total_loan_amount": float(loan_agg["total_loan_amount"] or 0.0),
        "total_outstanding": total_outstanding,
        "avg_loan_size": float(loan_agg["avg_loan_size"] or 0.0),
        "npl_outstanding": npl_outstanding,
        "watch_outstanding": watch_outstanding,
        "performing_outstanding": performing_outstanding,
        "npl_ratio_pct": _pct(npl_outstanding, total_outstanding),
        "watch_ratio_pct": _pct(watch_outstanding, total_outstanding),
        "loan_to_deposit_pct": _pct(total_outstanding, total_balance),
    }


def build_segment_matrix(
    customers: QuerySet[Customer],
    accounts: QuerySet[Account],
    transactions: QuerySet[Transaction],
    loans: QuerySet[Loan],
) -> list[dict[str, Any]]:
    """Compare all five customer segments across customers, balances, transactions, digital, and loans."""
    cust_map = {
        row["segment"]: row
        for row in customers.values("segment").annotate(
            customers=Count("customer_id"),
            avg_age=Avg("age"),
            avg_tenure=Avg("tenure_years"),
        )
    }
    acct_map = {
        row["segment"]: row
        for row in accounts.values("segment").annotate(
            accounts=Count("account_id"),
            total_balance=Sum("balance"),
        )
    }
    txn_map = {
        row["segment"]: row
        for row in transactions.values("segment").annotate(
            transactions=Count("transaction_id"),
            txn_value=Sum("amount"),
            digital_txns=Count("transaction_id", filter=Q(is_digital=True)),
        )
    }
    loan_map = {
        row["segment"]: row
        for row in loans.values("segment").annotate(
            borrowers=Count("customer_id", distinct=True),
            loan_amount=Sum("loan_amount"),
            loan_outstanding=Sum("outstanding_balance"),
            npl_outstanding=Sum("outstanding_balance", filter=Q(loan_status="Non-Performing")),
        )
    }

    total_customers = sum(v["customers"] for v in cust_map.values())
    total_balance = sum(float(v["total_balance"] or 0.0) for v in acct_map.values())

    rows = []
    for seg in SEGMENT_ORDER:
        c = cust_map.get(seg, {})
        a = acct_map.get(seg, {})
        t = txn_map.get(seg, {})
        l = loan_map.get(seg, {})

        seg_custs = int(c.get("customers", 0))
        seg_bal = float(a.get("total_balance") or 0.0)
        seg_txns = int(t.get("transactions", 0))
        seg_dig = int(t.get("digital_txns", 0))
        seg_out = float(l.get("loan_outstanding") or 0.0)
        seg_npl = float(l.get("npl_outstanding") or 0.0)

        rows.append(
            {
                "segment": seg,
                "customers": seg_custs,
                "customer_share_pct": _pct(seg_custs, total_customers),
                "avg_age": round(float(c.get("avg_age") or 0.0), 1),
                "avg_tenure": round(float(c.get("avg_tenure") or 0.0), 2),
                "accounts": int(a.get("accounts", 0)),
                "total_balance": seg_bal,
                "balance_share_pct": _pct(seg_bal, total_balance),
                "avg_balance_per_customer": seg_bal / seg_custs if seg_custs else 0.0,
                "transactions": seg_txns,
                "txn_value": float(t.get("txn_value") or 0.0),
                "digital_pct": _pct(seg_dig, seg_txns),
                "borrowers": int(l.get("borrowers", 0)),
                "loan_amount": float(l.get("loan_amount") or 0.0),
                "loan_outstanding": seg_out,
                "npl_pct": _pct(seg_npl, seg_out),
            }
        )
    return rows


def build_regional_summary(
    customers: QuerySet[Customer],
    accounts: QuerySet[Account],
    transactions: QuerySet[Transaction],
    loans: QuerySet[Loan],
) -> list[dict[str, Any]]:
    """Aggregate customer, deposit, transaction, and loan KPIs by region."""
    cust_map = {
        r["region"]: r["cnt"]
        for r in customers.values("region").annotate(cnt=Count("customer_id"))
    }
    acct_map = {
        r["region"]: float(r["bal"] or 0.0)
        for r in accounts.values("region").annotate(bal=Sum("balance"))
    }
    txn_map = {
        r["region"]: r
        for r in transactions.values("region").annotate(
            cnt=Count("transaction_id"),
            val=Sum("amount"),
            dig=Count("transaction_id", filter=Q(is_digital=True)),
        )
    }
    loan_map = {
        r["region"]: r
        for r in loans.values("region").annotate(
            out=Sum("outstanding_balance"),
            npl=Sum("outstanding_balance", filter=Q(loan_status="Non-Performing")),
        )
    }

    rows = []
    for reg in REGION_ORDER:
        t = txn_map.get(reg, {})
        l = loan_map.get(reg, {})
        out_val = float(l.get("out") or 0.0)
        npl_val = float(l.get("npl") or 0.0)
        t_cnt = int(t.get("cnt", 0))
        t_dig = int(t.get("dig", 0))
        rows.append(
            {
                "region": reg,
                "customers": int(cust_map.get(reg, 0)),
                "total_balance": acct_map.get(reg, 0.0),
                "transactions": t_cnt,
                "txn_value": float(t.get("val") or 0.0),
                "digital_pct": _pct(t_dig, t_cnt),
                "loan_outstanding": out_val,
                "npl_pct": _pct(npl_val, out_val),
            }
        )
    return rows


def build_monthly_trends(transactions: QuerySet[Transaction]) -> list[dict[str, Any]]:
    """Compute monthly transaction volume, value, and digital adoption rate."""
    raw = (
        transactions.values("month")
        .annotate(
            count=Count("transaction_id"),
            value=Sum("amount"),
            digital_count=Count("transaction_id", filter=Q(is_digital=True)),
            digital_value=Sum("amount", filter=Q(is_digital=True)),
        )
        .order_by("month")
    )
    results = []
    for r in raw:
        cnt = int(r["count"] or 0)
        dig = int(r["digital_count"] or 0)
        results.append(
            {
                "month": r["month"],
                "count": cnt,
                "traditional_count": cnt - dig,
                "digital_count": dig,
                "value": float(r["value"] or 0.0),
                "digital_value": float(r["digital_value"] or 0.0),
                "digital_pct": _pct(dig, cnt),
            }
        )
    return results


def build_channel_breakdown(transactions: QuerySet[Transaction]) -> list[dict[str, Any]]:
    """Compute transaction volume, value, and share by channel."""
    raw = {
        r["channel"]: r
        for r in transactions.values("channel").annotate(
            count=Count("transaction_id"),
            value=Sum("amount"),
            avg_amount=Avg("amount"),
        )
    }
    total_cnt = sum(int(v["count"]) for v in raw.values())
    total_val = sum(float(v["value"] or 0.0) for v in raw.values())

    rows = []
    for ch in CHANNEL_ORDER:
        item = raw.get(ch)
        if not item:
            continue
        cnt = int(item["count"])
        val = float(item["value"] or 0.0)
        rows.append(
            {
                "channel": ch,
                "is_digital": ch in {"Mobile", "Internet"},
                "count": cnt,
                "count_pct": _pct(cnt, total_cnt),
                "value": val,
                "value_pct": _pct(val, total_val),
                "avg_amount": float(item["avg_amount"] or 0.0),
            }
        )
    return rows


def build_transaction_type_breakdown(transactions: QuerySet[Transaction]) -> list[dict[str, Any]]:
    """Compute transaction count and value by transaction type."""
    raw = list(
        transactions.values("transaction_type")
        .annotate(
            count=Count("transaction_id"),
            value=Sum("amount"),
            avg_amount=Avg("amount"),
            digital_count=Count("transaction_id", filter=Q(is_digital=True)),
        )
        .order_by("-value")
    )
    total_val = sum(float(r["value"] or 0.0) for r in raw)
    for r in raw:
        r["value"] = float(r["value"] or 0.0)
        r["avg_amount"] = float(r["avg_amount"] or 0.0)
        r["value_pct"] = _pct(r["value"], total_val)
        r["digital_pct"] = _pct(r["digital_count"], r["count"])
    return raw


def build_customer_analytics(customers: QuerySet[Customer]) -> dict[str, Any]:
    """Compute gender, age group, tenure, and branch distributions."""
    gender_rows = list(
        customers.values("gender")
        .annotate(
            count=Count("customer_id"),
            avg_age=Avg("age"),
            avg_tenure=Avg("tenure_years"),
        )
        .order_by("gender")
    )
    total = sum(r["count"] for r in gender_rows)
    for r in gender_rows:
        r["pct"] = _pct(r["count"], total)
        r["avg_age"] = round(float(r["avg_age"] or 0.0), 1)
        r["avg_tenure"] = round(float(r["avg_tenure"] or 0.0), 2)

    age_map = {
        r["age_group"]: r
        for r in customers.values("age_group").annotate(
            count=Count("customer_id"),
            avg_tenure=Avg("tenure_years"),
        )
    }
    age_rows = []
    for ag in AGE_GROUP_ORDER:
        item = age_map.get(ag, {"count": 0, "avg_tenure": 0.0})
        age_rows.append(
            {
                "age_group": ag,
                "count": int(item["count"]),
                "pct": _pct(item["count"], total),
                "avg_tenure": round(float(item["avg_tenure"] or 0.0), 2),
            }
        )

    tenure_buckets = [
        ("0-1 yr", customers.filter(tenure_years__lt=1).count()),
        ("1-3 yrs", customers.filter(tenure_years__gte=1, tenure_years__lt=3).count()),
        ("3-5 yrs", customers.filter(tenure_years__gte=3, tenure_years__lt=5).count()),
        ("5+ yrs", customers.filter(tenure_years__gte=5).count()),
    ]
    tenure_rows = [
        {"bucket": label, "count": cnt, "pct": _pct(cnt, total)}
        for label, cnt in tenure_buckets
    ]

    branch_rows = list(
        Branch.objects.annotate(
            customer_count=Count("customers", filter=Q(customers__in=customers))
        )
        .values("branch_id", "branch_name", "region", "branch_type", "customer_count")
        .order_by("-customer_count", "branch_id")
    )

    stats = customers.aggregate(
        min_age=Min("age"),
        max_age=Max("age"),
        min_tenure=Min("tenure_years"),
        max_tenure=Max("tenure_years"),
    )

    return {
        "gender_rows": gender_rows,
        "age_rows": age_rows,
        "tenure_rows": tenure_rows,
        "branch_rows": branch_rows,
        "stats": stats,
    }


def build_account_analytics(accounts: QuerySet[Account], customers: QuerySet[Customer]) -> dict[str, Any]:
    """Compute account type, status, and top-10 multi-account customer balances."""
    total_bal = float(accounts.aggregate(s=Sum("balance"))["s"] or 0.0)
    total_cnt = accounts.count()

    by_type = list(
        accounts.values("account_type")
        .annotate(
            count=Count("account_id"),
            total_balance=Sum("balance"),
            avg_balance=Avg("balance"),
            dormant_count=Count("account_id", filter=Q(account_status="Dormant")),
        )
        .order_by("-total_balance")
    )
    for r in by_type:
        r["total_balance"] = float(r["total_balance"] or 0.0)
        r["avg_balance"] = float(r["avg_balance"] or 0.0)
        r["balance_pct"] = _pct(r["total_balance"], total_bal)
        r["count_pct"] = _pct(r["count"], total_cnt)

    by_status = list(
        accounts.values("account_status")
        .annotate(count=Count("account_id"), total_balance=Sum("balance"))
        .order_by("account_status")
    )
    for r in by_status:
        r["total_balance"] = float(r["total_balance"] or 0.0)
        r["count_pct"] = _pct(r["count"], total_cnt)
        r["balance_pct"] = _pct(r["total_balance"], total_bal)

    top_customers = list(
        accounts.values(
            "customer_id",
            "customer__segment",
            "customer__region",
            "customer__gender",
            "customer__age",
            "customer__tenure_years",
        )
        .annotate(
            account_count=Count("account_id"),
            total_balance=Sum("balance"),
        )
        .order_by("-total_balance")[:10]
    )
    for idx, row in enumerate(top_customers, start=1):
        row["rank"] = idx
        row["total_balance"] = float(row["total_balance"] or 0.0)
        row["share_pct"] = _pct(row["total_balance"], total_bal)

    multi_account_customers = (
        accounts.values("customer_id")
        .annotate(acct_cnt=Count("account_id"))
        .filter(acct_cnt__gt=1)
        .count()
    )

    return {
        "by_type": by_type,
        "by_status": by_status,
        "top_customers": top_customers,
        "multi_account_customers": multi_account_customers,
        "total_customers_in_scope": customers.count(),
    }


def build_loan_analytics(loans: QuerySet[Loan]) -> dict[str, Any]:
    """Compute loan portfolio breakdown by status, loan type, and top risk exposures."""
    total_out = float(loans.aggregate(s=Sum("outstanding_balance"))["s"] or 0.0)

    status_map = {
        r["loan_status"]: r
        for r in loans.values("loan_status").annotate(
            count=Count("loan_id"),
            loan_amount=Sum("loan_amount"),
            outstanding=Sum("outstanding_balance"),
        )
    }
    by_status = []
    for st in LOAN_STATUS_ORDER:
        item = status_map.get(st, {"count": 0, "loan_amount": 0.0, "outstanding": 0.0})
        out_val = float(item["outstanding"] or 0.0)
        by_status.append(
            {
                "loan_status": st,
                "count": int(item["count"]),
                "loan_amount": float(item["loan_amount"] or 0.0),
                "outstanding": out_val,
                "outstanding_pct": _pct(out_val, total_out),
            }
        )

    by_type = list(
        loans.values("loan_type")
        .annotate(
            count=Count("loan_id"),
            borrowers=Count("customer_id", distinct=True),
            total_loan_amount=Sum("loan_amount"),
            outstanding=Sum("outstanding_balance"),
            avg_loan=Avg("loan_amount"),
            npl_outstanding=Sum("outstanding_balance", filter=Q(loan_status="Non-Performing")),
        )
        .order_by("-outstanding")
    )
    for r in by_type:
        out_val = float(r["outstanding"] or 0.0)
        npl_val = float(r["npl_outstanding"] or 0.0)
        r["loan_amount"] = float(r["total_loan_amount"] or 0.0)
        r["outstanding"] = out_val
        r["avg_loan"] = float(r["avg_loan"] or 0.0)
        r["npl_pct"] = _pct(npl_val, out_val)
        r["share_pct"] = _pct(out_val, total_out)

    top_risk_loans = list(
        loans.filter(loan_status__in=["Non-Performing", "Watch"])
        .select_related("customer")
        .order_by("-outstanding_balance")[:15]
    )

    over_principal_count = loans.filter(is_over_principal=True).count()

    return {
        "by_status": by_status,
        "by_type": by_type,
        "top_risk_loans": top_risk_loans,
        "over_principal_count": over_principal_count,
    }


def get_assessment_content() -> dict[str, Any]:
    """Structured content answering every assessment brief & presentation Q&A item."""
    business_questions = [
        "Which customer segments drive customer volume versus deposit value, and how should relationship coverage differ?",
        "How fast are digital channels (Mobile & Internet) being adopted across segments and months, and where do physical branches still dominate?",
        "Which branches, regions, and account types hold the highest deposit concentration or dormancy risk?",
        "Where is credit risk concentrated across loan types, segments, and regions, and which non-performing exposures require immediate recovery?",
        "What data-quality gaps exist in core extracts, and how do they affect executive KPI reporting?",
    ]

    recommendations = [
        {
            "title": "1. Tiered Segment Strategy: High-Touch Corporate & Institutional vs Digital Retail",
            "finding": "Retail accounts for 49.7% of customers (993) but only 13.1% of deposits (484.8M RWF; 488K RWF/customer), whereas Corporate (16.5% of customers) holds 43.3% of deposits (1.60B RWF; 4.88M RWF/customer) and Institutional Banking averages 5.99M RWF/customer.",
            "meaning": "Treating all segments with the same service model wastes relationship-manager capacity on low-balance accounts while risking churn among high-value corporate depositors.",
            "action": "Assign dedicated relationship managers and treasury cash-management bundles to Corporate and Institutional clients, while migrating Retail servicing to low-cost Mobile/Internet self-service.",
        },
        {
            "title": "2. Credit Risk Remediation in SME, Agribusiness & Retail Lending",
            "finding": "SME (7.4% NPL), Agribusiness (7.4% NPL), and Retail (6.3% NPL; 1.07B RWF outstanding) carry materially higher non-performing loan ratios than Institutional Banking (1.6% NPL).",
            "meaning": "Over 80% of credit exposure sits in Retail, SME, and Agribusiness where delinquency erodes interest margin and ties up capital.",
            "action": "Deploy automated 30-day Watch-list early-warning alerts, align Agribusiness repayment schedules with seasonal harvest cash flows, and tighten collateral/cash-flow underwriting for SME loans.",
        },
        {
            "title": "3. Accelerate Digital Channel Migration Beyond ~43% Adoption",
            "finding": "Digital channels (Mobile + Internet) account for ~43.1% of total transactions across segments (Institutional Banking lags at 41.6%), leaving ~57% on Branch, ATM, POS, and Agent channels.",
            "meaning": "High physical branch reliance increases cost-to-serve and limits real-time behavioral data capture for cross-selling.",
            "action": "Launch fee incentives for Mobile/Internet transfers and loan repayments, embed guided digital onboarding at branches, and introduce a Corporate/Institutional bulk-payment portal.",
        },
        {
            "title": "4. Dormant Account Reactivation & Deposit Retention Campaign",
            "finding": "A notable share of deposit accounts are Dormant while top multi-account customers hold outsized shares of Fixed Deposit and Savings balances.",
            "meaning": "Dormant accounts signal early attrition and idle customer relationships, while deposit concentration creates liquidity sensitivity if top depositors withdraw.",
            "action": "Trigger automated SMS/Mobile reactivation offers (zero-fee first transfer or savings bonus) for dormant accounts and lock in top depositors with tiered Fixed Deposit renewal rates.",
        },
        {
            "title": "5. Core-Banking Data Governance & Loan Balance Reconciliation",
            "finding": "Raw extracts contained 12 missing Ages, 8 missing Balances, 25 missing Channels, and 206 loans where Outstanding_Balance exceeds Loan_Amount.",
            "meaning": "Unvalidated missing fields distort segment KPIs, and over-principal loan balances indicate either unseparated accrued penalties or data posting errors.",
            "action": "Enforce mandatory field validation at customer/account capture, add channel tagging in transaction middleware, and run a credit-operations audit on the 206 over-principal loans.",
        },
    ]

    qa_prep = [
        {
            "question": "Why did you choose these core KPIs?",
            "answer": "They cover the full banking value chain: growth (Customers, Tenure), funding base (Total & Avg Deposits, Dormancy), operating efficiency (Txn Volume/Value, Digital Adoption %), and asset quality (Loan Outstanding, NPL Ratio).",
        },
        {
            "question": "How did you define Digital Adoption?",
            "answer": "Digital Adoption % = (Mobile transactions + Internet transactions) / Total transactions. Both count-based (~43.1%) and value-based digital shares are tracked, with 'Unknown' channels conservatively treated as non-digital.",
        },
        {
            "question": "Which segment would you prioritize first?",
            "answer": "Corporate & Institutional Banking for deposit retention and treasury cross-sell (highest balance per customer at 4.88M–5.99M RWF), alongside SME/Retail for digital migration and NPL reduction.",
        },
        {
            "question": "What is the difference between Customer Count and Account Count?",
            "answer": "2,000 unique customers hold 2,543 accounts because many customers maintain multiple accounts (e.g., Savings + Current or Fixed Deposit). Customer-level averages must aggregate accounts by Customer_ID first.",
        },
        {
            "question": "Which segment poses the highest credit risk?",
            "answer": "SME and Agribusiness share the highest NPL rate at 7.4%, while Retail holds the largest absolute outstanding balance (1.07B RWF) at a 6.3% NPL ratio.",
        },
        {
            "question": "What additional data would you request next?",
            "answer": "Interest rates & fee revenue per product (for customer profitability), loan collateral values & days-past-due aging buckets, customer income/turnover, and digital login frequency.",
        },
    ]

    return {
        "business_questions": business_questions,
        "recommendations": recommendations,
        "qa_prep": qa_prep,
    }
