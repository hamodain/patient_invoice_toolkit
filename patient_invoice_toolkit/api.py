import frappe
from frappe import _
from frappe.utils import nowdate

@frappe.whitelist()
def submit_encounter_as_invoice(encounter_name):
    """
    Convert a Patient Encounter into a single Sales Invoice (Draft).
    - Allowed only once per Encounter.
    - Invoice will include drugs, lab tests, procedures, and therapies.
    """
    # 1. Fetch Encounter
    encounter = frappe.get_doc("Patient Encounter", encounter_name)

    # 2. Prevent duplicate invoice creation
    if encounter.sales_invoice:
        return {
            "status": "exists",
            "invoice": encounter.sales_invoice,
            "message": _("Invoice already created for this Encounter.")
        }

    # 3. Validate mandatory fields
    if not encounter.patient:
        frappe.throw(_("Patient is required"))
    patient_doc = frappe.get_doc("Patient", encounter.patient)
    if not patient_doc.customer:
        frappe.throw(_("Patient must be linked to a Customer"))

    # 4. Create Sales Invoice Draft
    invoice = frappe.new_doc("Sales Invoice")
    invoice.customer = patient_doc.customer
    invoice.patient = encounter.patient
    invoice.patient_name = patient_doc.patient_name
    invoice.posting_date = nowdate()
    invoice.due_date = nowdate()
    invoice.remarks = _("Auto-generated from Encounter: {0}").format(encounter_name)

    # 5. Add Medications
    for drug in getattr(encounter, "drug_prescription", []):
        if drug.drug_code and frappe.db.exists("Item", drug.drug_code):
            invoice.append("items", {
                "item_code": drug.drug_code,
                "qty": drug.get("quantity", 1),
                "rate": drug.get("amount", 0),
                "description": _("Medication: {0}").format(drug.drug_name)
            })

    # 6. Add Investigations
    for lab in getattr(encounter, "lab_test_prescription", []):
        if lab.lab_test_code and frappe.db.exists("Lab Test Template", lab.lab_test_code):
            tmpl = frappe.get_doc("Lab Test Template", lab.lab_test_code)
            if tmpl.item:
                invoice.append("items", {
                    "item_code": tmpl.item,
                    "qty": 1,
                    "rate": tmpl.lab_test_rate or 0,
                    "description": _("Investigation: {0}").format(tmpl.lab_test_name)
                })

    # 7. Add Procedures (with consumables if available)
    for proc in getattr(encounter, "procedure_prescription", []):
        if proc.procedure and frappe.db.exists("Clinical Procedure Template", proc.procedure):
            tmpl = frappe.get_doc("Clinical Procedure Template", proc.procedure)
            if tmpl.item:
                invoice.append("items", {
                    "item_code": tmpl.item,
                    "qty": 1,
                    "rate": tmpl.rate or 0,
                    "description": _("Procedure: {0}").format(tmpl.template)
                })
            for c in getattr(tmpl, "consumables", []):
                if c.item:
                    invoice.append("items", {
                        "item_code": c.item,
                        "qty": c.quantity or 1,
                        "rate": 0,
                        "description": _("Consumable: {0}").format(c.item)
                    })

    # 8. Add Therapies (Rehabilitation sessions)
    for th in getattr(encounter, "therapies", []):
        if th.therapy_type and frappe.db.exists("Therapy Type", th.therapy_type):
            tmpl = frappe.get_doc("Therapy Type", th.therapy_type)
            if tmpl.item:
                invoice.append("items", {
                    "item_code": tmpl.item,
                    "qty": th.get("no_of_sessions", 1),
                    "rate": tmpl.rate or 0,
                    "description": _("Rehabilitation: {0}").format(tmpl.therapy_type)
                })

    # 9. Validate items
    if not invoice.items:
        frappe.throw(_("No items to invoice for this Encounter"))

    # 10. Calculate totals and save as Draft
    invoice.calculate_taxes_and_totals()
    invoice.insert()
    invoice.save()

    # 11. Link Invoice to Encounter
    encounter.db_set("sales_invoice", invoice.name)
    frappe.db.commit()

    # 12. Return success response
    return {
        "status": "success",
        "invoice": invoice.name,
        "message": _("Invoice {0} has been created successfully.").format(invoice.name)
    }
