import frappe
from frappe import _
from frappe.utils import nowdate, flt

# ------------------------
# Helpers
# ------------------------

def get_doctor_cost_center(encounter):
    """يحاول يجيب الكوست سنتر من الطبيب، ثم القسم، ثم الشركة."""
    practitioner = getattr(encounter, "practitioner", None) or getattr(encounter, "referring_practitioner", None)
    cc = None

    # A) من Healthcare Practitioner (أشهر أسماء الحقول)
    if practitioner and frappe.db.exists("Healthcare Practitioner", practitioner):
        hp_meta = frappe.get_meta("Healthcare Practitioner")
        for fname in ("cost_center", "default_cost_center", "income_cost_center", "custom_cost_center"):
            if hp_meta.get_field(fname):
                val = frappe.db.get_value("Healthcare Practitioner", practitioner, fname)
                if val:
                    cc = val
                    break

    # B) من القسم (Department/Healthcare Department)
    if not cc and getattr(encounter, "department", None):
        for doctype, field in (("Healthcare Department", "cost_center"), ("Department", "cost_center")):
            if frappe.db.exists(doctype, encounter.department):
                try:
                    val = frappe.db.get_value(doctype, encounter.department, field)
                except Exception:
                    val = None
                if val:
                    cc = val
                    break

    # C) من الشركة كفfallback
    if not cc:
        company = getattr(encounter, "company", None) or frappe.db.get_default("company")
        if company:
            for fname in ("cost_center", "default_cost_center"):
                try:
                    val = frappe.db.get_value("Company", company, fname)
                except Exception:
                    val = None
                if val:
                    cc = val
                    break
    return cc


def push_cc_and_service_unit(inv, encounter):
    """
    يحط الكوست سنتر + الـService Unit على الهيدر وعلى البنود.
    - نستخدم الاسمين المحتملين لـ Service Unit: service_unit / healthcare_service_unit
    """
    service_unit = getattr(encounter, "service_unit", None)
    doctor_cc = get_doctor_cost_center(encounter)

    # ===== Header =====
    if service_unit:
        for fname in ("service_unit", "healthcare_service_unit"):
            if inv.meta.has_field(fname):
                inv.set(fname, service_unit)
        # تحديث داخلي احتياطي حتى لو الميتا مش شايف الحقل (كاش قديم)
        inv.update({"service_unit": service_unit, "healthcare_service_unit": service_unit})

    if doctor_cc and inv.meta.has_field("cost_center"):
        inv.cost_center = doctor_cc

    # ===== Items =====
    for it in inv.items:
        # cost center على مستوى البند
        if doctor_cc and hasattr(it, "meta") and it.meta.has_field("cost_center"):
            it.cost_center = doctor_cc
        # service unit على مستوى البند
        if service_unit and hasattr(it, "meta"):
            for fname in ("service_unit", "healthcare_service_unit"):
                if it.meta.has_field(fname):
                    it.set(fname, service_unit)


# ------------------------
# Main API
# ------------------------

@frappe.whitelist()
def submit_encounter_as_invoice(encounter_name):
    """
    Convert a Patient Encounter into a single Sales Invoice (Draft).
    - Allowed only once per Encounter.
    - Invoice will include drugs, lab tests, procedures, and therapies.
    - NEW: يملأ Cost Center (من الطبيب) + Service Unit (من المقابلة) تلقائياً.
    """
    # 1) Fetch Encounter
    encounter = frappe.get_doc("Patient Encounter", encounter_name)

    # 2) Prevent duplicate invoice creation
    if encounter.sales_invoice:
        return {
            "status": "exists",
            "invoice": encounter.sales_invoice,
            "message": _("Invoice already created for this Encounter.")
        }

    # 3) Validate mandatory fields
    if not encounter.patient:
        frappe.throw(_("Patient is required"))
    patient_doc = frappe.get_doc("Patient", encounter.patient)
    if not patient_doc.customer:
        frappe.throw(_("Patient must be linked to a Customer"))

    # 4) Create Sales Invoice Draft
    invoice = frappe.new_doc("Sales Invoice")
    invoice.customer = patient_doc.customer
    invoice.patient = encounter.patient
    invoice.patient_name = patient_doc.patient_name
    invoice.posting_date = nowdate()
    invoice.due_date = nowdate()
    invoice.remarks = _("Auto-generated from Encounter: {0}").format(encounter_name)

    # 5) Add Medications
    for drug in getattr(encounter, "drug_prescription", []):
        if drug.drug_code and frappe.db.exists("Item", drug.drug_code):
            invoice.append("items", {
                "item_code": drug.drug_code,
                "qty": drug.get("quantity", 1),
                "rate": flt(drug.get("amount", 0)),
                "description": _("Medication: {0}").format(drug.drug_name) if getattr(drug, "drug_name", None) else _("Medication")
            })

    # 6) Add Investigations
    for lab in getattr(encounter, "lab_test_prescription", []):
        if lab.lab_test_code and frappe.db.exists("Lab Test Template", lab.lab_test_code):
            tmpl = frappe.get_doc("Lab Test Template", lab.lab_test_code)
            if getattr(tmpl, "item", None):
                invoice.append("items", {
                    "item_code": tmpl.item,
                    "qty": 1,
                    "rate": flt(getattr(tmpl, "lab_test_rate", 0)),
                    "description": _("Investigation: {0}").format(getattr(tmpl, "lab_test_name", tmpl.name))
                })

    # 7) Add Procedures (with consumables if available)
    for proc in getattr(encounter, "procedure_prescription", []):
        if proc.procedure and frappe.db.exists("Clinical Procedure Template", proc.procedure):
            tmpl = frappe.get_doc("Clinical Procedure Template", proc.procedure)
            if getattr(tmpl, "item", None):
                invoice.append("items", {
                    "item_code": tmpl.item,
                    "qty": 1,
                    "rate": flt(getattr(tmpl, "rate", 0)),
                    "description": _("Procedure: {0}").format(getattr(tmpl, "template", tmpl.name))
                })
            for c in getattr(tmpl, "consumables", []) or []:
                if c.item:
                    invoice.append("items", {
                        "item_code": c.item,
                        "qty": c.quantity or 1,
                        "rate": flt(getattr(c, "rate", 0)),
                        "description": _("Consumable: {0}").format(c.item)
                    })

    # 8) Add Therapies (Rehabilitation sessions)
    for th in getattr(encounter, "therapies", []):
        if th.therapy_type and frappe.db.exists("Therapy Type", th.therapy_type):
            tmpl = frappe.get_doc("Therapy Type", th.therapy_type)
            if getattr(tmpl, "item", None):
                invoice.append("items", {
                    "item_code": tmpl.item,
                    "qty": th.get("no_of_sessions", 1),
                    "rate": flt(getattr(tmpl, "rate", 0)),
                    "description": _("Rehabilitation: {0}").format(getattr(tmpl, "therapy_type", tmpl.name))
                })

    # 9) Validate items
    if not invoice.items:
        frappe.throw(_("No items to invoice for this Encounter"))

    # 9.1) ضع الـCost Center + Service Unit قبل الحسابات
    push_cc_and_service_unit(invoice, encounter)

    # 10) Calculate totals and save as Draft
    invoice.calculate_taxes_and_totals()
    invoice.insert()

    # 10.1) Fallback قوي: كتابة Service Unit بعد الإدخال لو لسه فاضي (كاش قديم/اسم حقل مختلف)
    try:
        su_val = getattr(encounter, "service_unit", None)
        if su_val:
            # على الهيدر
            for fname in ("service_unit", "healthcare_service_unit"):
                if invoice.meta.has_field(fname) and not invoice.get(fname):
                    invoice.db_set(fname, su_val)
            # على البنود
            for it in invoice.items:
                if hasattr(it, "meta"):
                    for fname in ("service_unit", "healthcare_service_unit"):
                        if it.meta.has_field(fname) and not it.get(fname):
                            it.db_set(fname, su_val)
    except Exception:
        pass

    invoice.save()

    # 11) Link Invoice to Encounter
    encounter.db_set("sales_invoice", invoice.name)
    frappe.db.commit()

    # 12) Return success response
    return {
        "status": "success",
        "invoice": invoice.name,
        "message": _("Invoice {0} has been created successfully.").format(invoice.name)
    }
