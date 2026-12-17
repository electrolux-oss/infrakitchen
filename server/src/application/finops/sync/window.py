from datetime import date, timedelta


def add_months(day: date, months: int) -> date:
    """First day of the month ``months`` after (or before, when negative) the month of ``day``."""
    index = day.year * 12 + day.month - 1 + months
    return date(index // 12, index % 12 + 1, 1)


def sync_window(today: date, backfill_months: int, full: bool) -> tuple[date, date]:
    """Dates a sync fetches, the end is exclusive.

    A full sync goes back ``backfill_months`` months before the current one. An incremental sync
    refetches the previous and the current month, as providers keep adjusting recent costs
    (credits, refunds, late usage) for a while.
    """
    end = today + timedelta(days=1)
    start = add_months(today, -backfill_months if full else -1)
    return start, end


def months_window(date_from: date, date_to: date, today: date) -> tuple[date, date]:
    """Dates a sync of the whole months ``date_from`` to ``date_to`` fetches, the end is exclusive.

    The current month is fetched up to today, as no costs exist beyond.
    """
    start = date_from.replace(day=1)
    end = min(add_months(date_to, 1), today + timedelta(days=1))
    return start, end


def month_chunks(start: date, end: date) -> list[tuple[date, date]]:
    """Split ``[start, end)`` at month boundaries, so each month is fetched and stored on its own."""
    chunks: list[tuple[date, date]] = []
    chunk_start = start
    while chunk_start < end:
        chunk_end = min(add_months(chunk_start, 1), end)
        chunks.append((chunk_start, chunk_end))
        chunk_start = chunk_end
    return chunks
