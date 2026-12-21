#!/usr/bin/env python3
"""Tests editing on every example score: python3 tools/test_editor.py [MusicKit folder]

Reading a score and writing it again must keep every note. Then random changes are made, and each
must do what it says to its own note and leave all the others alone.
"""
import collections, glob, os, random, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import editor

TRIES = int(os.environ.get('TRIES', 12))


def rows(s):
    """part -> its notes as [start, end, pitch, loudness, settings]"""
    ref = lambda v: repr(s['tables'][v['table']]) if isinstance(v, dict) else v
    sets = [{k: ref(v) for k, v in p.items() if k != 'velocity'} for p in s['pars']]
    return {p['name']: [[n[0], 'to the end' if n[5][1] is None and n[1] >= s['seconds'] - .05 else n[1], n[2], n[3], sets[n[4]], n[5]] for n in p['notes']] for p in s['parts']}


def same(a, b, skip=()):
    close = lambda x, y: x == y or isinstance(x, (int, float)) and isinstance(y, (int, float)) and abs(x - y) <= .002 + 2e-4 * abs(x)
    if any(not close(a[i], b[i]) for i in range(4) if i not in skip): return False
    if 4 in skip: return True
    return set(a[4]) == set(b[4]) and all(close(a[4][k], b[4][k]) for k in a[4])


def main():
    rnd = random.Random(1); bad = collections.Counter(); done = collections.Counter(); refused = 0
    with tempfile.TemporaryDirectory() as tmp:
        kit = editor.MusicKit(os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else None, tmp)
        for path in sorted(glob.glob(kit.scores + '/*.score')):
            name = os.path.basename(path)[:-6]
            first = kit.answer('example', {'name': name}); again = kit.show(name, first['text'])
            assert again['text'] == first['text'], name
            before = rows(again)
            for _ in range(TRIES):
                part = rnd.choice(list(before)); i = rnd.randrange(len(before[part])); n = before[part][i]; k = n[5][0]
                what = rnd.choice(['semitones', 'shift', 'lasts', 'amp', 'set', 'delete', 'add'])
                if what == 'lasts' and n[5][1] is None: continue
                own = [k for k, v in n[4].items() if isinstance(v, (int, float)) and k != 'amp']
                if what == 'set' and not own: continue
                key = rnd.choice(own) if own else ''
                op = {'op': 'set', 'notes': [[part, k]], **{'semitones': {'semitones': 2}, 'shift': {'shift': .02}, 'lasts': {'lasts': n[5][1] is not None and n[1] - n[0] + .01},
                      'amp': {'amp': .123, 'velocity': True}, 'set': {'set': {key: '0.321'}}}.get(what, {})}
                if what == 'delete': op = {'op': 'delete', 'notes': [[part, k]]}
                if what == 'add': op = {'op': 'add', 'notes': [[part, k]], 'start': n[0] + .0123, 'lasts': .5, 'freq': 333}
                try: r = kit.answer('change', {'name': name, 'text': first['text'], 'ops': [op]})
                except editor.Trouble as e: refused += 1; print(name, what, 'refused:', e); continue
                after = rows(r); done[what] += 1; problem = None
                new = [x for x in after.get(part, []) if [part, x[5][0]] in r['changed']]
                rest = [x for x in after.get(part, []) if x not in new]; was = before[part][:i] + before[part][i + 1:]
                if what == 'add': was = before[part]
                if len(rest) != len(was): problem = f'{len(was)} other notes became {len(rest)}'
                else:
                    # a neighbour held until this note begins may end at another time
                    wrong = [(a, b) for a, b in zip(was, rest) if not same(a, b, (1,) if what in ('shift', 'delete') else ())]
                    if wrong: problem = f'another note changed: {wrong[0]}'
                if what != 'delete' and len(new) != 1: problem = 'lost the note'
                elif what == 'semitones' and (abs(new[0][2] / n[2] - 2 ** (1 / 6)) > 1e-3 or not same(n, new[0], (2, 4))): problem = (n, new[0])
                elif what == 'shift' and not (-.001 <= new[0][0] - n[0] <= .0215 and same(n, new[0], (0, 1))): problem = (n, new[0])
                elif what == 'lasts' and not (-.002 <= new[0][1] - n[1] <= .0125 and same(n, new[0], (1,))): problem = (n, new[0])
                elif what == 'amp' and (abs(new[0][3] - .123) > 1e-4 or not same(n, new[0], (3, 4))): problem = (n, new[0])
                elif what == 'set' and (new[0][4][key] != .321 or not same({**dict(enumerate(n)), 4: {**n[4], key: .321}}, new[0])): problem = (n, new[0])
                elif what == 'add' and not (abs(new[0][2] - 333) < .01 and abs(new[0][3] - n[3]) < 1e-4): problem = (n, new[0])
                for p in before:
                    if p != part and before[p] and not (len(before[p]) == len(after.get(p, [])) and all(same(a, b) for a, b in zip(before[p], after[p]))): problem = f'part {p} changed'
                if problem: bad[what] += 1; print(f'{name} {part} #{i} {what}: {problem}'[:600])
    print(f"{sum(done.values())} changes, {sum(bad.values())} wrong, {refused} refused: {dict(done)}; wrong: {dict(bad)}")
    sys.exit(bool(bad))


main()
