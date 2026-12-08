"""Validation helpers, access-control decorators, and bill export helpers."""
import csv
import io
from datetime import datetime
from functools import wraps

from flask import flash, g, redirect, session, url_for


class ValidationError(Exception):
    """Raised for bad user input. The message is shown to the user as-is."""


def to_int(value, field, minimum=None):
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        raise ValidationError(f"{field} must be a whole number.")
    if minimum is not None and number < minimum:
        raise ValidationError(f"{field} cannot be less than {minimum}.")
    return number


def to_float(value, field, minimum=None, maximum=None):
    try:
        number = float(str(value).strip())
    except (TypeError, ValueError):
        raise ValidationError(f"{field} must be a number.")
    if number != number:  # NaN
        raise ValidationError(f"{field} must be a number.")
    if minimum is not None and number < minimum:
        raise ValidationError(f"{field} cannot be less than {minimum}.")
    if maximum is not None and number > maximum:
        raise ValidationError(f"{field} cannot be more than {maximum}.")
    return number


def parse_date(value, field="Date", required=False):
    """Return an ISO date string (YYYY-MM-DD) or None. Rejects impossible dates."""
    value = (value or "").strip()
    if not value:
        if required:
            raise ValidationError(f"{field} is required.")
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date().isoformat()
    except ValueError:
        raise ValidationError(f"{field} must be a valid date in YYYY-MM-DD format.")


def money(value):
    return f"{float(value):,.2f}"


# ---- access control -------------------------------------------------------
def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            flash("Please log in to continue.", "warning")
            return redirect(url_for("auth.login"))
        return view(*args, **kwargs)
    return wrapped


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            flash("Please log in to continue.", "warning")
            return redirect(url_for("auth.login"))
        if g.user["role"] != "admin":
            flash("Only the admin can open that page.", "danger")
            return redirect(url_for("billing.new_bill"))
        return view(*args, **kwargs)
    return wrapped


# ---- bill exports ---------------------------------------------------------
def bill_csv(sale, items):
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["GreenLeaf Grocers"])
    w.writerow(["Bill no", sale["sale_id"], "Date", sale["sale_date"], "Time", sale["sale_time"], "Cashier", sale["cashier"]])
    w.writerow([])
    w.writerow(["Product", "Quantity", "Unit price", "Line total"])
    for it in items:
        w.writerow([it["name"], it["quantity"], f"{it['price']:.2f}", f"{it['quantity'] * it['price']:.2f}"])
    w.writerow([])
    w.writerow(["Subtotal", "", "", f"{sale['subtotal']:.2f}"])
    w.writerow([f"Discount ({sale['discount_percent']:g}%)", "", "", f"-{sale['subtotal'] - sale['total_amount']:.2f}"])
    w.writerow(["TOTAL", "", "", f"{sale['total_amount']:.2f}"])
    return out.getvalue()


def bill_pdf(sale, items):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A5
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A5, leftMargin=14 * mm, rightMargin=14 * mm, topMargin=12 * mm, bottomMargin=12 * mm)
    styles = getSampleStyleSheet()
    story = [Paragraph("GreenLeaf Grocers", styles["Title"]),
             Paragraph(f"Bill no. {sale['sale_id']} &nbsp;|&nbsp; {sale['sale_date']} {sale['sale_time']} &nbsp;|&nbsp; Cashier: {sale['cashier']}", styles["Normal"]),
             Spacer(1, 6 * mm)]
    rows = [["Product", "Qty", "Price", "Total"]]
    for it in items:
        rows.append([it["name"], it["quantity"], f"{it['price']:.2f}", f"{it['quantity'] * it['price']:.2f}"])
    rows.append(["", "", "Subtotal", f"{sale['subtotal']:.2f}"])
    rows.append(["", "", f"Discount {sale['discount_percent']:g}%", f"-{sale['subtotal'] - sale['total_amount']:.2f}"])
    rows.append(["", "", "TOTAL", f"{sale['total_amount']:.2f}"])
    t = Table(rows, colWidths=[62 * mm, 14 * mm, 28 * mm, 24 * mm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2e7d4f")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"), ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
        ("LINEBELOW", (0, 0), (-1, len(items)), 0.25, colors.lightgrey), ("FONTSIZE", (0, 0), (-1, -1), 9)]))
    story += [t, Spacer(1, 8 * mm), Paragraph("Thank you for shopping with us!", styles["Normal"])]
    doc.build(story)
    return buf.getvalue()
