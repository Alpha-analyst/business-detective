"""Money in the dataset's own currency: crore and lakh for rupees, K/M/bn for others."""
from __future__ import annotations

from decimal import Decimal

SYMBOL = {"INR": "₹", "GBP": "£", "USD": "$", "EUR": "€"}


def money(v, currency: str = "INR", sign: bool = False) -> str:
    v = Decimal(str(v))
    s = "−" if v < 0 else ("+" if sign and v > 0 else "")
    a = abs(v)
    sym = SYMBOL.get(currency, currency + " ")
    if currency == "INR":
        if a >= 10**7:
            return f"{s}{sym}{a / 10**7:,.2f} crore"
        if a >= 10**5:
            return f"{s}{sym}{a / 10**5:,.2f} lakh"
        return f"{s}{sym}{a:,.0f}"
    for div, unit in ((10**9, "bn"), (10**6, "M"), (10**3, "K")):
        if a >= div:
            return f"{s}{sym}{a / div:,.2f}{unit}"
    return f"{s}{sym}{a:,.2f}"
