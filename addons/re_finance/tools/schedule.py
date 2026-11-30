"""Payment schedule computation.

Pure Python (no Odoo imports) so that it can be unit tested on its own.
"""
from dateutil.relativedelta import relativedelta

TOLERANCE = 0.000001


def _round_2(amount):
    return round(amount, 2)


def build_schedule(
    total,
    down_percent,
    delivery_percent,
    count,
    interval_months,
    start_date,
    delivery_date=None,
    fee=0.0,
    round_amount=_round_2,
):
    """Split ``total`` into payment lines whose sum is exactly ``total``.

    The reservation ``fee`` (already part of the price) is shown as its own
    line and deducted from the down payment. Rounding differences go to the
    last regular installment.

    Returns a list of dicts: ``kind`` (reservation, down, installment,
    delivery), ``number`` (installments only), ``due_date`` and ``amount``.
    Raises ``ValueError`` with a short code when the input cannot be split.
    """
    if total <= 0:
        raise ValueError("total")
    if count < 0 or (count and interval_months < 1):
        raise ValueError("count")

    down = round_amount(total * down_percent / 100.0)
    delivery = round_amount(total * delivery_percent / 100.0)
    remaining = round_amount(total - down - delivery)

    if count:
        each = round_amount(remaining / count)
        amounts = [each] * (count - 1)
        amounts.append(round_amount(remaining - each * (count - 1)))
        if min(amounts) <= TOLERANCE:
            raise ValueError("count")
    else:
        amounts = []
        # Nothing to split: a rounding leftover goes to the last line.
        if delivery_percent:
            delivery = round_amount(total - down)
        else:
            down = round_amount(total)

    if fee > down + TOLERANCE:
        raise ValueError("fee")

    lines = []

    def add(kind, due_date, amount, number=0):
        if amount > TOLERANCE:
            lines.append({
                "kind": kind,
                "number": number,
                "due_date": due_date,
                "amount": amount,
            })

    add("reservation", start_date, round_amount(fee))
    add("down", start_date, round_amount(down - fee))
    last_date = start_date
    for number, amount in enumerate(amounts, start=1):
        last_date = start_date + relativedelta(months=interval_months * number)
        add("installment", last_date, amount, number)
    add("delivery", delivery_date or last_date, delivery)
    return lines
