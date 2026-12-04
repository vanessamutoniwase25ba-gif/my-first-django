from django import template

register = template.Library()


@register.filter
def rwf_compact(value) -> str:
    """Format large RWF amounts cleanly as B, M, or K."""
    try:
        num = float(value or 0)
    except (TypeError, ValueError):
        return "0 RWF"

    abs_num = abs(num)
    if abs_num >= 1_000_000_000:
        return f"{num / 1_000_000_000:,.2f}B RWF"
    if abs_num >= 1_000_000:
        return f"{num / 1_000_000:,.1f}M RWF"
    if abs_num >= 1_000:
        return f"{num / 1_000:,.1f}K RWF"
    return f"{num:,.0f} RWF"


@register.filter
def rwf_exact(value) -> str:
    """Format exact RWF currency values with thousand separators."""
    try:
        return f"{float(value or 0):,.0f} RWF"
    except (TypeError, ValueError):
        return "0 RWF"
