frappe.query_reports["Patient Encounter Invoice Status"] = {
    "filters": [
        {
            fieldname: "from_date",
            label: __("From Date"),
            fieldtype: "Date",
            default: frappe.datetime.add_days(frappe.datetime.get_today(), -30),
        },
        {
            fieldname: "to_date",
            label: __("To Date"),
            fieldtype: "Date",
            default: frappe.datetime.get_today(),
        },
        {
            fieldname: "payment_status",
            label: __("Payment Status"),
            fieldtype: "Select",
            options: [
                "",
                __("Paid"),
                __("Unpaid"),
                __("Overdue"),
                __("Partly Paid")
            ],
            default: __("Unpaid")   
        },
        {
            fieldname: "patient",
            label: __("Patient"),
            fieldtype: "Link",
            options: "Patient"
        },
        {
            fieldname: "practitioner",
            label: __("Healthcare Practitioner"),
            fieldtype: "Link",
            options: "Healthcare Practitioner"
        }
    ]
};
