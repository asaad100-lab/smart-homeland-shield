#!/usr/bin/env python3
"""Generate paper-ready tables (Markdown, Arabic captions) from results/summary_all.csv.
python3 analysis/make_tables.py  -> results/tables.md"""
import csv, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def f2(x):
    try: return "%.2f" % float(x)
    except Exception: return "-"

def pct(x):
    try: return "%.1f%%" % (100 * float(x))
    except Exception: return "-"

def main():
    rows = list(csv.DictReader(open(os.path.join(ROOT, "results", "summary_all.csv"))))
    out = []
    # Table: matched cross-validation (X cells), one row per layer per cell
    xv = [r for r in rows if r["group"].startswith("X")]
    xv.sort(key=lambda r: (r["group"], r["layer"]))
    out.append("## جدول التحقق المتقاطع (X1-X13): نفس الإعدادات عبر الطبقات الثلاث")
    out.append("| الخلية | الطريق | التدفق | النفاذ | التباعد كم | الراديو | الطبقة | التسليم k/n | PDR [Wilson] | التأخير الوسيط (ث) [Q1-Q3] |")
    out.append("|---|---|---|---|---|---|---|---|---|---|")
    for r in xv:
        out.append("| %s | %s | %s | %s | %s | %s | %s | %s/%s | %s [%s-%s] | %s [%s-%s] |" % (
            r["group"], r["road"], r["q"], r["pen"], r["spacing_km"], r["radio"], r["layer"],
            r["reports_delivered"], r["reports_total"], pct(r["pdr"]), pct(r["pdr_lo"]), pct(r["pdr_hi"]),
            f2(r["delay_med"]), f2(r["delay_q25"]), f2(r["delay_q75"])))
    # Table: full matrix (python layer), one row per cell
    fv = [r for r in rows if not r["group"].startswith("X")]
    fv.sort(key=lambda r: (r["group"], r["road"], r["q"], r["pen"], r["spacing_km"], r["radio"], r["layer"]))
    out.append("")
    out.append("## جدول النتائج الكامل (طبقة بايثون، 30 بذرة لكل خلية)")
    out.append("| المجموعة | الطريق | التدفق | النفاذ | التباعد كم | الراديو | الطبقة | التسليم k/n | PDR [Wilson] | التأخير الوسيط (ث) | القفزات | تغطية60 |")
    out.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for r in fv:
        out.append("| %s | %s | %s | %s | %s | %s | %s | %s/%s | %s [%s-%s] | %s | %s | %s |" % (
            r["group"], r["road"], r["q"], r["pen"], r["spacing_km"], r["radio"], r["layer"],
            r["reports_delivered"], r["reports_total"], pct(r["pdr"]), pct(r["pdr_lo"]), pct(r["pdr_hi"]),
            f2(r["delay_med"]), f2(r["hops_med"]), f2(r["cov60"])))
    open(os.path.join(ROOT, "results", "tables.md"), "w").write("\n".join(out) + "\n")
    print("tables:", len(xv), "X-rows,", len(fv), "full-rows -> results/tables.md")

if __name__ == "__main__": main()
