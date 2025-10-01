frappe.ui.form.on('Patient Encounter', {
    refresh(frm) {
        if (frm.doc.docstatus === 1) {
            // Show "Send" button if no invoice exists
            if (!frm.doc.sales_invoice) {
                frm.add_custom_button(__('Send'), () => {
                    frappe.call({
                        method: 'patient_invoice_toolkit.api.submit_encounter_as_invoice',
                        args: { encounter_name: frm.doc.name },
                        freeze: true,
                        freeze_message: __('Please wait... Creating invoice'),
                    }).then(r => {
                        if (r.message) {
                            if (r.message.status === "success") {
                                // Show success alert under the form
                                frm.dashboard.set_headline_alert(
                                    __('Invoice {0} created successfully')
                                        .replace("{0}", r.message.invoice),
                                    'green'
                                );
                                frm.reload_doc(); // Refresh to show linked invoice
                            } else if (r.message.status === "exists") {
                                frappe.msgprint({
                                    title: __('Already Sent'),
                                    message: __('Invoice {0} already exists for this Encounter.')
                                        .replace("{0}", r.message.invoice),
                                    indicator: 'orange'
                                });
                            }
                        }
                    });
                }, __('Actions'), 'btn-primary');
            } else {
                // If invoice already exists, show "View Invoice" button
                frm.add_custom_button(__('View Invoice'), () => {
                    frappe.set_route('Form', 'Sales Invoice', frm.doc.sales_invoice);
                }, __('Actions'));
            }
        }
    }
});
