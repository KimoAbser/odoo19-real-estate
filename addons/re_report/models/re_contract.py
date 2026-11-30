import base64

from odoo import models

# Bilingual labels printed on documents, whatever the user's language.
TYPE_LABELS = {
    "reservation": ("Reservation Fee", "رسوم الحجز"),
    "down": ("Down Payment", "دفعة المقدم"),
    "installment": ("Installment", "قسط"),
    "delivery": ("Delivery Payment", "دفعة الاستلام"),
}


class ReContract(models.Model):
    _inherit = "re.contract"

    def _re_report_schedule(self):
        """Schedule printed on the contract.

        Before activation the installments do not exist yet, so a preview is
        computed from the payment plan.
        """
        self.ensure_one()
        lines = self.installment_ids.filtered(lambda line: not line.cancelled).sorted(
            lambda line: (line.due_date, line.sequence)
        )
        if lines:
            values = [
                (line.installment_type, line.number, line.due_date, line.amount) for line in lines
            ]
        elif self.plan_id and self.state in ("draft", "waiting"):
            values = [
                (v["installment_type"], v["number"], v["due_date"], v["amount"])
                for v in self._prepare_installment_values()
            ]
        else:
            values = []
        return [
            dict(self._re_labels(kind, number), due_date=due_date, amount=amount)
            for kind, number, due_date, amount in values
        ]

    def _re_report_schedule_status(self):
        """Installments with their collection status, for the customer statement."""
        self.ensure_one()
        lines = self.installment_ids.filtered(lambda line: not line.cancelled).sorted(
            lambda line: (line.due_date, line.sequence)
        )
        return [
            dict(
                self._re_labels(line.installment_type, line.number),
                due_date=line.due_date,
                amount=line.amount,
                paid=line.amount_paid,
                residual=line.amount_residual,
                overdue=line.is_overdue,
            )
            for line in lines
        ]

    @staticmethod
    def _re_labels(kind, number):
        english, arabic = TYPE_LABELS[kind]
        if kind == "installment":
            english, arabic = "%s %s" % (english, number), "%s %s" % (arabic, number)
        return {"label_en": english, "label_ar": arabic}

    def _re_qr_image(self):
        """QR code identifying the contract, as a data URI."""
        self.ensure_one()
        content = "\n".join([
            "Contract: %s" % self.name,
            "Unit: %s" % self.unit_id.code,
            "Date: %s" % self.date,
            "Total: %.2f %s" % (self.price_total, self.currency_id.name),
        ])
        png = self.env["ir.actions.report"].barcode("QR", content, width=160, height=160)
        return "data:image/png;base64,%s" % base64.b64encode(png).decode()
