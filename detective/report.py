"""Printable investigation report."""
from __future__ import annotations

import html
from decimal import Decimal


def money(v) -> str:
    v = Decimal(str(v))
    s = "−" if v < 0 else ""
    a = abs(v)
    return f"{s}₹{a / 10**7:,.2f} crore" if a >= 10**7 else f"{s}₹{a / 10**5:,.2f} lakh" if a >= 10**5 else f"{s}₹{a:,.0f}"


def to_html(label: str, inv: dict) -> str:
    e = html.escape
    t = inv["totals"]
    eff = "".join(f"<tr><td>{e(x['name'])}</td><td class=n>{money(x['amount'])}</td></tr>" for x in inv["effects"])
    drv = "".join(
        f"<li><b>{e(d['effect_name'])}: {e(', '.join(d['segment'].values()))}</b> {money(d['amount'])}<br>{e(d['explain'])}</li>"
        for d in inv["drivers"])
    p0, p1 = inv["period0"], inv["period1"]
    return f"""<!doctype html><html lang=en><meta charset=utf-8><title>Investigation: {e(label)}</title>
<style>body{{font:15px/1.55 system-ui,sans-serif;max-width:820px;margin:40px auto;padding:0 20px;color:#15181d}}
table{{border-collapse:collapse;width:100%;margin:12px 0 24px}}td{{padding:6px 0;border-top:1px solid #e4e7ec}}
.n{{text-align:right;font-variant-numeric:tabular-nums}}li{{margin-bottom:14px}}.m{{color:#667085;font-size:13px}}</style>
<h1>Why operating profit changed</h1>
<p class=m>{e(label)}. {e(p0[0])} to {e(p0[1])} compared with {e(p1[0])} to {e(p1[1])}.</p>
<p>Revenue went from {money(t['revenue0'])} to {money(t['revenue1'])}. Operating profit went from {money(t['profit0'])} to {money(t['profit1'])}.</p>
<h2>Profit bridge</h2><table><tr><td>Operating profit, earlier period</td><td class=n>{money(t['profit0'])}</td></tr>{eff}
<tr><td><b>Operating profit, later period</b></td><td class=n><b>{money(t['profit1'])}</b></td></tr></table>
<h2>Where it happened</h2><ol>{drv}</ol>
<p class=m>The bridge is exact arithmetic on the data and adds up to the paisa. Reasons given for each driver are hypotheses
drawn from patterns in the data and need to be confirmed with the business.</p></html>"""
