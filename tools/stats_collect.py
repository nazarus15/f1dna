#!/usr/bin/env python3
"""Збирає лічильники відвідувань сайту з Abacus в один stats.json.
Abacus віддає ~30 відповідей за хвилину, тому читаємо повільно (≈2 с на ключ)
і лише те, що могло змінитися: підсумки, поточні тиждень/місяць, сьогодні й учора.
Минулі дні беруться з попереднього stats.json (не змінюються).
Використання: python3 stats_collect.py <шлях до stats.json>
"""
import json, os, sys, time, datetime, urllib.request, urllib.error
from zoneinfo import ZoneInfo

NS = 'nazarus15-f1dna'
START = '20261126'
TABS = ['board', 'team', 'results', 'analytics', 'rivals', 'season', 'calendar',
        'p-table', 'p-player', 'p-round', 'p-dyn', 'p-acc', 'p-rec', 'p-duo']
WHO = ['dev-mobile', 'dev-desktop', 'src-telegram', 'src-direct', 'src-search', 'src-social', 'src-other',
       'vis-new', 'vis-back', 'dur-a10s', 'dur-b1m', 'dur-c3m', 'dur-d10m', 'dur-e30m', 'dur-f30p', 'depth-multi']
def _tz():
    for name in ('Europe/Kyiv', 'Europe/Kiev'):
        try:
            return ZoneInfo(name)
        except Exception:
            pass
    # запасний варіант: EET/EEST за правилом ЄС (остання неділя березня/жовтня, 01:00 UTC)
    class Kyiv(datetime.tzinfo):
        def _dst(self, dt):
            y = dt.year
            def last_sun(m):
                d = datetime.datetime(y, m, 31 if m in (3, 10) else 30)
                return d - datetime.timedelta(days=(d.weekday() + 1) % 7)
            s, e = last_sun(3).replace(hour=1), last_sun(10).replace(hour=1)
            u = dt.replace(tzinfo=None) - datetime.timedelta(hours=2)
            return s <= u < e
        def utcoffset(self, dt): return datetime.timedelta(hours=3 if self._dst(dt) else 2)
        def dst(self, dt): return datetime.timedelta(hours=1 if self._dst(dt) else 0)
        def tzname(self, dt): return 'EEST' if self._dst(dt) else 'EET'
    return Kyiv()
K = _tz()
calls = 0


def get(key):
    global calls
    url = f'https://abacus.jasoncameron.dev/get/{NS}/{key}'
    for attempt in range(8):
        calls += 1
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'f1dna-stats'}), timeout=20) as r:
                v = json.load(r).get('value', 0)
                time.sleep(2.1)
                return max(0, int(v or 0))
        except urllib.error.HTTPError as e:
            if e.code == 404:
                time.sleep(2.1)
                return 0
            if e.code == 429:
                time.sleep(20 + 10 * attempt)
                continue
            time.sleep(5)
        except Exception:
            time.sleep(5)
    raise RuntimeError(f'не вдалося прочитати {key}')


def iso_week(d):
    y, w, _ = d.isocalendar()
    return f'{y}W{w:02d}'


def main(path):
    old = {}
    if os.path.exists(path):
        try:
            old = json.load(open(path, encoding='utf-8'))
        except Exception:
            old = {}
    now = datetime.datetime.now(K)
    today = now.date()
    start = datetime.date(int(START[:4]), int(START[4:6]), int(START[6:]))
    days = dict(old.get('days', {}))
    # дні, які треба (пере)читати: сьогодні, учора і всі відсутні
    need = []
    d = start
    while d <= today:
        ds = d.strftime('%Y%m%d')
        if ds not in days or d >= today - datetime.timedelta(days=1):
            need.append(ds)
        d += datetime.timedelta(days=1)
    for ds in need:
        rec = {'v': get('views-' + ds), 'u': get('uniq-' + ds)}
        # години дня — лише якщо в той день були перегляди (економимо запити)
        rec['h'] = [get(f'h-{ds}{h:02d}') for h in range(24)] if rec['v'] else [0] * 24
        days[ds] = rec
    wk, pwk = iso_week(today), iso_week(today - datetime.timedelta(days=7))
    mo = today.strftime('%Y%m')
    pm = (today.replace(day=1) - datetime.timedelta(days=1)).strftime('%Y%m')
    weeks = dict(old.get('weeks', {}))
    months = dict(old.get('months', {}))
    for w in {wk, pwk}:
        weeks[w] = get('uniqw-' + w)
    for m in {mo, pm}:
        months[m] = get('uniqm-' + m)
    out = {
        'updated': now.isoformat(timespec='seconds'),
        'start': START,
        'totals': {'views': get('views'), 'visitors': get('visitors')},
        'days': dict(sorted(days.items())),
        'weeks': dict(sorted(weeks.items())),
        'months': dict(sorted(months.items())),
        'hour': [get(f'hour-{h:02d}') for h in range(24)],
        'dow': [get(f'dow-{i}') for i in range(1, 8)],
        'who': {k: get(k) for k in WHO},
        'tabs': {t: get('tab-' + t) for t in TABS},
    }
    json.dump(out, open(path, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print(f'ok: {calls} запитів, днів {len(out["days"])}, переглядів {out["totals"]["views"]}')


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'stats.json')
