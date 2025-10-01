import frappe
from frappe import _
from frappe.utils import flt, getdate

def execute(filters=None):
    if not filters:
        filters = {}

    columns = [
        {"label": _("Encounter"), "fieldname": "encounter", "fieldtype": "Link", "options": "Patient Encounter", "width": 180},
        {"label": _("Patient"), "fieldname": "patient", "fieldtype": "Link", "options": "Patient", "width": 150},
        {"label": _("Practitioner"), "fieldname": "practitioner", "fieldtype": "Link", "options": "Healthcare Practitioner", "width": 150},
        {"label": _("Encounter Date"), "fieldname": "encounter_date", "fieldtype": "Date", "width": 120},
        {"label": _("Invoice"), "fieldname": "invoice", "fieldtype": "Link", "options": "Sales Invoice", "width": 180},
        {"label": _("Payment Status"), "fieldname": "payment_status", "fieldtype": "Data", "width": 120},
    ]

    data = []

    # تحويل التواريخ من نصوص إلى كائنات تاريخ
    from_date = getdate(filters.get("from_date")) if filters.get("from_date") else None
    to_date = getdate(filters.get("to_date")) if filters.get("to_date") else None

    conditions = []
    if from_date and to_date:
        conditions.append(f"pe.encounter_date BETWEEN '{from_date}' AND '{to_date}'")

    if filters.get("patient"):
        conditions.append(f"pe.patient = '{filters.get('patient')}'")

    if filters.get("practitioner"):
        conditions.append(f"pe.practitioner = '{filters.get('practitioner')}'")

    where_clause = " AND ".join(conditions) if conditions else "1=1"

    encounters = frappe.db.sql(f"""
        SELECT
            pe.name AS encounter,
            pe.patient,
            pe.practitioner,
            pe.encounter_date,
            pe.sales_invoice AS invoice,
            si.docstatus AS docstatus,
            si.due_date,
            si.outstanding_amount,
            si.grand_total
        FROM
            `tabPatient Encounter` pe
        LEFT JOIN
            `tabSales Invoice` si ON si.name = pe.sales_invoice
        WHERE {where_clause}
        ORDER BY pe.encounter_date DESC
    """, as_dict=1)

    for e in encounters:
        payment_status = _("N/A")

        if e.invoice:
            outstanding = flt(e.outstanding_amount or 0)
            grand_total = flt(e.grand_total or 0)

            if outstanding == 0:
                payment_status = _("Paid")
            elif e.due_date and getdate() > getdate(e.due_date):
                payment_status = _("Overdue")
            elif outstanding == grand_total:
                payment_status = _("Unpaid")
            else:
                payment_status = _("Partly Paid")

        # فلترة حسب حالة الدفع
        if filters.get("payment_status") and payment_status != filters.get("payment_status"):
            continue

        data.append({
            "encounter": e.encounter,
            "patient": e.patient,
            "practitioner": e.practitioner,
            "encounter_date": e.encounter_date,
            "invoice": e.invoice,
            "payment_status": payment_status
        })

    return columns, data
