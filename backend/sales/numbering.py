"""Document numbers from a locked per-series, per-year counter (audit B4-05).

Invoices take their number when they are issued, never as drafts, so deleting a draft leaves no hole and two
parallel issues get consecutive numbers. The prefix comes from company settings; the counter does not depend
on it, so renaming the prefix mid-year continues the same sequence.
"""
import re

from django.db import IntegrityError, transaction

SUFFIX = re.compile(r'-(\d{4})-(\d+)$')


def _highest_existing(model, year):
    """Largest sequence already used for `year` in `model` (any prefix): seeds a new counter row."""
    best = 0
    for number in model.objects.filter(number__contains=f'-{year}-').values_list('number', flat=True):
        m = SUFFIX.search(number or '')
        if m and m.group(1) == str(year):
            best = max(best, int(m.group(2)))
    return best


def allocate(model, series, prefix, year):
    """Return the next number for `series` in `year`. Must run inside the caller's transaction."""
    from .models import DocumentCounter
    with transaction.atomic():
        counter = DocumentCounter.objects.select_for_update().filter(series=series, year=year).first()
        if counter is None:
            try:
                with transaction.atomic():
                    counter = DocumentCounter.objects.create(series=series, year=year,
                                                             last=_highest_existing(model, year))
            except IntegrityError:  # another request created it first
                pass
            counter = DocumentCounter.objects.select_for_update().get(series=series, year=year)
        counter.last += 1
        counter.save(update_fields=['last'])
        return f'{prefix}-{year}-{counter.last:04d}'
