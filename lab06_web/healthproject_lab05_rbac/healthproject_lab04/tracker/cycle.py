"""Menstrual-cycle estimation helpers (pure Python).

Predictions are simple averages of the user's own history and are NOT medically
guaranteed.  Nothing here diagnoses anything.
"""
import calendar
from datetime import date, timedelta
from statistics import mean

CYCLE_DISCLAIMER = ('These dates are estimates based only on the periods you have logged. Cycles vary and '
                    'predictions are not medically guaranteed. This is not a contraception or fertility tool, '
                    'and it cannot diagnose anything. See a healthcare professional if your cycle changes or you are worried.')


def cycle_lengths(starts):
    """Gaps (days) between consecutive period start dates; ignores implausible gaps."""
    ordered = sorted(starts)
    gaps = [(b - a).days for a, b in zip(ordered, ordered[1:])]
    return [g for g in gaps if 15 <= g <= 60]


def predict(starts, ends_by_start, default_cycle=28, default_period=5, today=None):
    """starts: list of dates.  ends_by_start: {start: end or None}.  Returns a dict or None."""
    today = today or date.today()
    if not starts:
        return None
    ordered = sorted(starts)
    last = ordered[-1]
    gaps = cycle_lengths(ordered)[-6:]
    cycle_len = round(mean(gaps)) if gaps else default_cycle
    lengths = [(ends_by_start[s] - s).days + 1 for s in ordered if ends_by_start.get(s)]
    period_len = round(mean(lengths[-6:])) if lengths else default_period
    next_start = last + timedelta(days=cycle_len)
    irregular = bool(len(gaps) >= 3 and max(gaps) - min(gaps) > 7)
    return {
        'last_start': last, 'cycle_length': cycle_len, 'period_length': period_len,
        'basis': 'your history' if gaps else 'your profile averages',
        'cycles_used': len(gaps),
        'next_start': next_start, 'next_end': next_start + timedelta(days=period_len - 1),
        'days_until': (next_start - today).days,
        'overdue_days': max(0, (today - next_start).days),
        'irregular': irregular,
        'day_of_cycle': (today - last).days + 1 if today >= last else None,
    }


def month_grid(year, month, period_days, predicted_days, symptom_days, today=None):
    """Weeks (Mon-Sun) of day dicts for a calendar widget."""
    today = today or date.today()
    weeks = []
    for week in calendar.Calendar(firstweekday=0).monthdatescalendar(year, month):
        weeks.append([{
            'date': d, 'day': d.day, 'in_month': d.month == month, 'today': d == today,
            'period': d in period_days, 'predicted': d in predicted_days and d not in period_days,
            'symptom': d in symptom_days,
        } for d in week])
    return weeks


def days_between(start, end):
    return {start + timedelta(days=i) for i in range((end - start).days + 1)}
