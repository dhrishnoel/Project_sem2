"""Health analytics: weekly/monthly reports, trend comparison, consistency score, insights.

This module is deliberately PURE PYTHON (no Django, no database).  It receives plain
"rows" (one dict per day, produced by stats.series) and the user's goals, and returns
plain dicts.  That makes every number reproducible and unit-testable - useful for an
MSc project, where you must be able to explain exactly how each figure is calculated.

Row format (one dict per calendar day, oldest first):
    {'date', 'label', 'water', 'sleep', 'steps', 'mood', 'weight', 'logged',
     'calories_in', 'meal_logged', 'calories_burned', 'minutes', 'workouts'}
Goals format:
    {'steps': 8000, 'water': 2.5, 'sleep': 8, 'minutes': 30, 'calories': 2000}
"""
from statistics import mean

DISCLAIMER = ('These figures describe what you have recorded in this app. They are not medical advice '
              'and are not a diagnosis. Talk to a healthcare professional about any health concern.')

CONSISTENCY_EXPLANATION = (
    'Consistency Score = the average, over your four daily goals (steps, water, sleep, exercise minutes), of how much of '
    'each goal you completed on each day. Each day counts min(actual / goal, 1), and a day with nothing logged counts 0. '
    'So 100 means every goal was fully met every day; 50 means you averaged half of your goals. '
    'It measures how regularly you log and reach your own targets. It is NOT a medically validated health score.')

CORE_GOALS = ('steps', 'water', 'sleep', 'minutes')   # same four goals as the dashboard "x of 4"
STABLE_BAND = 5.0                                     # +/- 5 % counts as "stable"
ADULT_SLEEP_MIN = 7.0                                 # commonly cited minimum for adults


# ---------------------------------------------------------------------------
#  helpers
# ---------------------------------------------------------------------------
def _avg(values, digits=1):
    values = [v for v in values if v is not None]
    return round(mean(values), digits) if values else None


def _value(row, goal_key):
    return row['minutes'] if goal_key == 'minutes' else row[goal_key]


def consistency_score(rows, goals):
    """Return {'score': 0-100, 'by_goal': {goal: 0-100}, 'days_all_met': n}."""
    if not rows:
        return {'score': 0, 'by_goal': {g: 0 for g in CORE_GOALS}, 'days_all_met': 0}
    by_goal = {}
    for g in CORE_GOALS:
        target = goals.get(g) or 0
        daily = [min((_value(r, g) or 0) / target, 1) if target else 0 for r in rows]
        by_goal[g] = round(mean(daily) * 100)
    score = round(mean(by_goal.values()))
    all_met = sum(1 for r in rows if all(goals.get(g) and (_value(r, g) or 0) >= goals[g] for g in CORE_GOALS))
    return {'score': score, 'by_goal': by_goal, 'days_all_met': all_met}


def goal_completion(rows, goals):
    """Share of daily goal checks FULLY met (e.g. 21 of 28 = 75 %)."""
    checks = met = 0
    for r in rows:
        for g in CORE_GOALS:
            target = goals.get(g)
            if not target:
                continue
            checks += 1
            if (_value(r, g) or 0) >= target:
                met += 1
    return {'met': met, 'checks': checks, 'pct': round(met / checks * 100) if checks else 0}


# ---------------------------------------------------------------------------
#  report for one period (a week, a month, ...)
# ---------------------------------------------------------------------------
def build_report(rows, goals):
    n_days = len(rows)
    logged = [r for r in rows if r['logged']]
    meal_days = [r for r in rows if r['meal_logged']]
    workout_days = [r for r in rows if r['workouts']]
    weights = [r['weight'] for r in rows if r['weight'] is not None]
    cons = consistency_score(rows, goals)
    comp = goal_completion(rows, goals)
    per_week = 7 / n_days if n_days else 0
    return {
        'days': n_days,
        'days_logged': len(logged),
        # averages over the days that have a daily log
        'avg_steps': round(mean(r['steps'] for r in logged)) if logged else None,
        'avg_sleep': _avg([r['sleep'] for r in logged]),
        'avg_water': _avg([r['water'] for r in logged], 2),
        # intake: only days with at least one meal logged; burn: every day (rest days count as 0)
        'avg_calories_in': round(mean(r['calories_in'] for r in meal_days)) if meal_days else None,
        'avg_calories_burned': round(sum(r['calories_burned'] for r in rows) / n_days) if n_days else None,
        'total_workout_minutes': sum(r['minutes'] for r in rows),
        'workout_sessions': sum(r['workouts'] for r in rows),
        'workout_days': len(workout_days),
        'workouts_per_week': round(len(workout_days) * per_week, 1),
        'avg_workout_minutes': round(sum(r['minutes'] for r in workout_days) / len(workout_days)) if workout_days else 0,
        'avg_weight': _avg(weights, 1),
        'weight_change': round(weights[-1] - weights[0], 1) if len(weights) >= 2 else None,
        'avg_mood': _avg([r['mood'] for r in logged if r['mood'] is not None]),
        'goal_completion': comp, 'consistency': cons,
        'steps_days_hit': sum(1 for r in rows if goals.get('steps') and r['steps'] >= goals['steps']),
        'water_days_hit': sum(1 for r in rows if goals.get('water') and r['water'] >= goals['water']),
        'sleep_days_hit': sum(1 for r in rows if goals.get('sleep') and r['sleep'] >= goals['sleep']),
        'minutes_days_hit': sum(1 for r in rows if goals.get('minutes') and r['minutes'] >= goals['minutes']),
    }


# ---------------------------------------------------------------------------
#  trend analysis: this period vs the previous one
# ---------------------------------------------------------------------------
# key, label, unit, how to judge a change: 'up' = higher is better, 'goal' = closer to goal is better
TREND_METRICS = [
    ('avg_steps', 'Average daily steps', 'steps', 'up'),
    ('avg_sleep', 'Average sleep', 'h', 'up'),
    ('avg_water', 'Average water intake', 'L', 'up'),
    ('avg_calories_in', 'Average calories eaten', 'kcal', 'goal'),
    ('avg_calories_burned', 'Average calories burned', 'kcal', 'up'),
    ('total_workout_minutes', 'Total workout time', 'min', 'up'),
    ('consistency', 'Consistency score', 'pts', 'up'),
]


def _metric_value(report, key):
    return report['consistency']['score'] if key == 'consistency' else report[key]


def compare_reports(current, previous, calorie_goal=None):
    """List of {label, current, previous, change, pct, verdict, symbol} - verdict in
    improved / declined / stable / no data."""
    out = []
    for key, label, unit, mode in TREND_METRICS:
        cur, prev = _metric_value(current, key), _metric_value(previous, key)
        item = {'key': key, 'label': label, 'unit': unit, 'current': cur, 'previous': prev,
                'change': None, 'pct': None, 'verdict': 'no data', 'symbol': '–'}
        if cur is not None and prev is not None:
            change = round(cur - prev, 2)
            pct = round((cur - prev) / prev * 100, 1) if prev else (0.0 if cur == 0 else 100.0)
            item.update(change=change, pct=pct)
            if abs(pct) < STABLE_BAND:
                item.update(verdict='stable', symbol='→')
            else:
                if mode == 'goal' and calorie_goal:
                    better = abs(cur - calorie_goal) < abs(prev - calorie_goal)
                else:
                    better = cur > prev
                item.update(verdict='improved' if better else 'declined', symbol='▲' if cur > prev else '▼')
        out.append(item)
    return out


def weight_trend(report, fitness_goal=''):
    """Weight is reported neutrally unless the user's own goal says which direction is good."""
    ch = report['weight_change']
    if ch is None:
        return None
    if abs(ch) < 0.2:
        return {'change': ch, 'verdict': 'stable'}
    wanted = {'lose_weight': -1, 'build_muscle': 1}.get(fitness_goal)
    if wanted is None:
        return {'change': ch, 'verdict': 'changed'}
    return {'change': ch, 'verdict': 'improved' if ch * wanted > 0 else 'declined'}


# ---------------------------------------------------------------------------
#  rule-based personalised insights
# ---------------------------------------------------------------------------
def _insight(level, title, text, evidence=''):
    return {'level': level, 'title': title, 'text': text, 'evidence': evidence}


def mood_sleep_pattern(rows, sleep_goal):
    """Pattern in the user's OWN data: mood on days the sleep goal was met vs missed."""
    met = [r['mood'] for r in rows if r['logged'] and r['mood'] is not None and r['sleep'] >= sleep_goal]
    missed = [r['mood'] for r in rows if r['logged'] and r['mood'] is not None and r['sleep'] < sleep_goal]
    if len(met) < 3 or len(missed) < 3:
        return None
    return {'met_avg': round(mean(met), 1), 'missed_avg': round(mean(missed), 1), 'n_met': len(met), 'n_missed': len(missed)}


def generate_insights(current, previous, goals, rows=None, fitness_goal='', limit=6):
    """Ordered rules -> list of insights.  Every insight states the numbers it is based on.
    No medical diagnosis is ever made."""
    if current['days_logged'] == 0:
        return [_insight('info', 'Start logging to unlock insights',
                         'Add a few daily logs, meals and workouts and this panel will analyse your own records.')]
    out = []
    days = current['days']

    # --- sleep
    s = current['avg_sleep']
    if s is not None and s < ADULT_SLEEP_MIN:
        out.append(_insight('warn', 'Sleep is below the usual recommendation',
                            'Your average sleep is below the 7+ hours recommended for most adults. Consider improving your sleep routine.',
                            f'Average {s} h over {current["days_logged"]} logged days.'))
    elif s is not None and goals.get('sleep') and current['sleep_days_hit'] >= days * 0.7:
        out.append(_insight('good', 'Sleep goal met on most days',
                            'You reached your sleep goal on most days. Keep the routine going.',
                            f'{current["sleep_days_hit"]} of {days} days.'))

    # --- water
    w, pw = current['avg_water'], previous['avg_water']
    if w is not None and pw and pw > 0 and (w - pw) / pw <= -0.10:
        out.append(_insight('warn', 'Water intake has dropped',
                            'Your water intake has decreased compared with the previous period.',
                            f'{w} L/day vs {pw} L/day before.'))
    elif w is not None and goals.get('water') and w < goals['water'] * 0.8:
        out.append(_insight('warn', 'Water intake is under your goal',
                            'You are drinking noticeably less than your own daily goal. Try the quick-add buttons through the day.',
                            f'{w} L/day vs goal {goals["water"]} L.'))
    elif w is not None and goals.get('water') and current['water_days_hit'] >= days * 0.7:
        out.append(_insight('good', 'Hydration on track', 'You met your water goal on most days.',
                            f'{current["water_days_hit"]} of {days} days.'))

    # --- workouts
    wd = current['workout_days']
    weekly = current['workouts_per_week']
    if wd == 0:
        out.append(_insight('info', 'No workouts logged', 'No workouts were logged in this period. Even a short walk counts.', ''))
    elif weekly >= 3:
        out.append(_insight('good', 'Consistent with workouts', 'You have been consistent with your workouts.',
                            f'{wd} workout days ({weekly} per week), {current["total_workout_minutes"]} min in total.'))
    else:
        out.append(_insight('info', 'Room for more movement', 'You worked out on fewer than three days per week.',
                            f'{wd} workout days in {days} days.'))

    # --- steps
    st, pst = current['avg_steps'], previous['avg_steps']
    if st is not None and pst and (st - pst) / pst >= 0.05:
        out.append(_insight('good', 'Step count improved', 'Your daily step count has improved.',
                            f'{st:,} steps/day vs {pst:,} before.'))
    elif st is not None and pst and (st - pst) / pst <= -0.05:
        out.append(_insight('warn', 'Step count dipped', 'Your daily step count is lower than in the previous period.',
                            f'{st:,} steps/day vs {pst:,} before.'))
    if goals.get('steps') and current['steps_days_hit'] <= days * 0.3 and st is not None:
        out.append(_insight('warn', 'Step goal often missed', 'You have missed your steps goal on several days.',
                            f'Reached on {current["steps_days_hit"]} of {days} days (goal {goals["steps"]:,}).'))

    # --- exercise goal
    if goals.get('minutes') and days - current['minutes_days_hit'] >= days * 0.6 and wd > 0:
        out.append(_insight('warn', 'Exercise goal missed on several days', 'You have missed your daily exercise-minutes goal on several days.',
                            f'Met on {current["minutes_days_hit"]} of {days} days.'))

    # --- calories (informational only)
    cal, cg = current['avg_calories_in'], goals.get('calories')
    if cal is not None and cg:
        if cal > cg * 1.15:
            out.append(_insight('info', 'Calories above your target', 'Your logged calories are above the target you set.', f'{cal} kcal/day vs goal {cg}.'))
        elif cal < cg * 0.7:
            out.append(_insight('info', 'Calories far below your target',
                                'Your logged calories are well below the target you set. Check that every meal is being logged.', f'{cal} kcal/day vs goal {cg}.'))

    # --- weight (neutral unless the user chose a goal)
    wt = weight_trend(current, fitness_goal)
    if wt and wt['verdict'] in ('improved', 'declined'):
        direction = 'moving toward' if wt['verdict'] == 'improved' else 'moving away from'
        out.append(_insight('good' if wt['verdict'] == 'improved' else 'info', 'Weight trend',
                            f'Your recorded weight is {direction} your stated goal.', f'Change {wt["change"]:+} kg over the period.'))

    # --- pattern in own data (a first step toward the ML stage)
    if rows:
        pat = mood_sleep_pattern(rows, goals.get('sleep') or 8)
        if pat and abs(pat['met_avg'] - pat['missed_avg']) >= 0.5:
            out.append(_insight('info', 'Sleep and mood pattern',
                                'In your own records, your mood differs between days you met your sleep goal and days you did not. '
                                'This is a pattern, not proof of cause.',
                                f'Mood {pat["met_avg"]}/5 (goal met, {pat["n_met"]} days) vs {pat["missed_avg"]}/5 ({pat["n_missed"]} days).'))

    # --- consistency
    sc = current['consistency']['score']
    if sc >= 75:
        out.append(_insight('good', 'High consistency', 'You logged and met your goals very regularly.', f'Consistency score {sc}/100.'))
    elif sc < 40:
        out.append(_insight('info', 'Log more regularly', 'More regular logging makes these insights more accurate.', f'Consistency score {sc}/100.'))

    order = {'warn': 0, 'good': 1, 'info': 2}
    out.sort(key=lambda i: order[i['level']])
    return out[:limit]


# ---------------------------------------------------------------------------
#  convenience: slice one long series into (current, previous) and weekly chunks
# ---------------------------------------------------------------------------
def split_current_previous(rows, period):
    """rows holds 2*period days (oldest first) -> (previous_rows, current_rows)."""
    return rows[:-period], rows[-period:]


def weekly_consistency(rows, goals, weeks=4):
    """Consistency score of each of the last `weeks` 7-day blocks (oldest first)."""
    out = []
    for i in range(weeks, 0, -1):
        chunk = rows[len(rows) - 7 * i: len(rows) - 7 * (i - 1)]
        if len(chunk) == 7:
            out.append({'label': f'{chunk[0]["label"]} – {chunk[-1]["label"]}', 'score': consistency_score(chunk, goals)['score']})
    return out
