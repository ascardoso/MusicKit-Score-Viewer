"""Reads and changes scorefiles in the plain form that the MusicKit itself writes.

Any scorefile becomes this form when the MusicKit reads it and writes it out (scoredump.m does
that): no variables, sums or loops, just one statement for each note. Score holds it, changes
it, and turns it back into text. Times are in beats here and in seconds outside.
"""
import re

TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|/\*.*?\*/|//[^\n]*|[^"/]+|.', re.S)
STICKY = {'noteOn', 'noteDur', 'noteUpdate'}
PITCH = ('freq', 'keyNum', 'freq1')


def split(text, at):
    """Splits at a character that is outside quotes and brackets."""
    out, cur, depth, quote, i = [], '', 0, False, 0
    while i < len(text):
        c = text[i]
        if quote:
            if c == '\\': cur += c; i += 1; c = text[i:i + 1]
            elif c == '"': quote = False
        elif c == '"': quote = True
        elif c in '([{': depth += 1
        elif c in ')]}': depth -= 1
        elif c == at and not depth:
            out.append(cur); cur = ''; i += 1
            continue
        cur += c; i += 1
    return out + [cur]


def short(v):
    """1.50000 -> 1.5, in numbers only."""
    parts = re.split(r'("(?:\\.|[^"\\])*")', v)
    return ''.join(p if i % 2 else re.sub(r'(?<![\w.])(-?\d+)\.(\d*?)0+(?!\d)', lambda m: m[1] + ('.' + m[2] if m[2] else ''), p)
                   for i, p in enumerate(parts))


def num(x):
    return short(f'{x:.5f}') if x == int(x) or abs(x) >= 1e-5 else '0'


def tidy(d):
    """Settings in a fixed order, so that the same score always gives the same text."""
    first = ('synthPatch', 'freq', 'keyNum', 'amp', 'velocity')
    return sorted(d.items(), key=lambda x: (first.index(x[0]) if x[0] in first else 9, x[0]))


class Event:
    def __init__(self, time, part, kind, dur, tag, pars):
        self.time, self.part, self.kind, self.dur, self.tag, self.pars = time, part, kind, dur, tag, pars

    @property
    def pitched(self):
        return self.kind in ('noteOn', 'noteDur') or self.kind == 'noteUpdate' and any(p in self.pars for p in PITCH)

    def text(self):
        head = num(self.dur) if self.kind == 'noteDur' else self.kind
        return f"{self.part} ({head}{'' if self.tag is None else ' ' + str(self.tag)})" + ''.join(
            (', ' if i else ' ') + f'{k}:{v}' for i, (k, v) in enumerate(tidy(self.pars))) + ';'


class Score:
    def __init__(self, text, about=None):
        m = re.match(r'\s*/\*(.*?)\*/', text, re.S)
        self.about = about if about is not None else m[1] if m else ''
        text = ''.join('' if t.startswith(('/*', '//')) else t for t in TOKEN.findall(text))
        self.info, self.parts, self.defs, self.events, self.rest = {}, {}, {}, [], []
        now, body = 0.0, False
        for s in split(text, ';'):
            s = s.strip()
            if not s or s.startswith('noteTagRange'): continue
            word = re.match(r'\w+', s)[0]
            if word == 'BEGIN': body = True
            elif word == 'END': break
            elif word == 't' and body: now = float(s.split()[1])
            elif word == 'info': self.info = self.pars(s[4:])
            elif word == 'part' and not body:
                for n in s[4:].split(','): self.parts[n.strip()] = {}
            elif re.match(r'(envelope|waveTable)\s+\w+\s*=', s): self.value(s)
            elif word in self.parts and not body: self.parts[word] = self.pars(s[len(word):])
            elif word in self.parts:
                m = re.match(r'\w+\s*\(\s*([\w.+-]+)(?:\s+(\d+))?\s*\)(.*)', s, re.S)
                kind = m[1] if m[1].startswith(('note', 'mute')) else 'noteDur'
                self.events.append(Event(now, word, kind, float(m[1]) if kind == 'noteDur' else None,
                                         int(m[2]) if m[2] else None, self.pars(m[3])))
            else: raise ValueError(f'Not understood: {s[:80]}')

    def value(self, v):
        """The MusicKit defines an envelope inside the first note that uses it. Definitions move to the
        top, so that the note can be changed or removed."""
        m = re.match(r'\s*(envelope|waveTable)\s+(\w+)\s*=\s*(.*)', v, re.S)
        if not m: return short(v.strip())
        self.defs[m[2]] = (m[1], short(re.sub(r'\s+', ' ', m[3].strip())))
        return m[2]

    def pars(self, s):
        out = {}
        for p in split(s, ','):
            if p.strip():
                k, v = split(p.strip(), ':')[0], p.strip().split(':', 1)[1]
                out[k.strip()] = self.value(v)
        return out

    def text(self):
        pars = lambda d: ', '.join(f'{k}:{v}' for k, v in tidy(d))
        out = [f'/*{self.about}*/', ''] if self.about.strip() else []
        if self.info: out.append(f'info {pars(self.info)};')
        tags = [e.tag for e in self.events if e.tag is not None]
        if tags: out.append(f'noteTagRange = {min(tags)} to {max(tags)};')
        for p, d in self.parts.items():
            out.append(f'part {p};')
            if d: out.append(f'{p} {pars(d)};')
        out += [''] + [f'{k} {n} = {v};' for n, (k, v) in sorted(self.defs.items())] + ['', 'BEGIN;']
        now = None
        for e in self.events:
            t = num(e.time)
            if t != now: out.append(f't {t};'); now = t
            out.append(e.text())
        return '\n'.join(out + ['END;', ''])

    # ---- changes. A note is named by its part and its place among that part's events. ----
    @property
    def beat(self): return 60 / float(self.info.get('tempo', 60))

    def line(self, part): return [e for e in self.events if e.part == part]

    def voice(self, e):
        """Every event of the same note tag, in order. Settings carry over from one to the next."""
        return [x for x in self.events if x.part == e.part and x.tag == e.tag] if e.tag is not None else [e]

    def base(self, e):
        """Settings for the whole part: from its declaration, and from updates that name no note."""
        d = {k: v for k, v in self.parts[e.part].items() if k not in ('synthPatch', 'synthPatchCount')}
        for x in self.line(e.part):
            if x is e: break
            if x.kind == 'noteUpdate' and x.tag is None: self.join(d, x.pars)
        return d

    def effective(self, e):
        """What a note is played with: its own settings, and those still in force from before."""
        d = {}
        for x in self.voice(e):
            if x.kind in STICKY: self.join(d, x.pars)
            if x is e: break
        return self.join(self.base(e), d)

    @staticmethod
    def join(d, new):
        if any(p in new for p in PITCH):
            for p in PITCH: d.pop(p, None)
        d.update(new)
        return d

    def keep(self, e, do):
        """Makes a change to e without changing the next note, which may rely on e's settings:
        what it would lose is written into it."""
        v = self.voice(e); g = self.group(e)
        after = next((x for x in v[v.index(g[-1]) + 1:] if x.pitched), None) if e.tag is not None else None
        before = self.effective(after) if after else {}
        do()
        if not after: return
        now = self.effective(after)
        lost = {k: v for k, v in before.items() if now.get(k) != v}
        after.pars.update(lost)

    def group(self, e):
        """The events that move with a note: for noteOn, all up to its noteOff."""
        if e.kind != 'noteOn': return [e]
        v = self.voice(e); out = [e]
        for x in v[v.index(e) + 1:]:
            if x.pitched: break
            out.append(x)
            if x.kind == 'noteOff': break
        return out

    def shift(self, e, d):
        g = self.group(e)
        if e.tag is not None:       # stay between the neighbours that share the tag
            v = self.voice(e); i, j = v.index(g[0]), v.index(g[-1])
            lo = v[i - 1].time if i else 0
            hi = v[j + 1].time if j + 1 < len(v) else float('inf')
            d = max(lo - g[0].time, min(hi - g[-1].time, d))
        d = max(d, -g[0].time)
        for x in g: x.time += d

    def end(self, e, beats):
        if e.kind == 'noteDur': e.dur = max(.01, beats); return
        g = self.group(e)
        if g[-1].kind != 'noteOff':
            raise ValueError('This note is held until the next one in its line begins, so its length follows that note.')
        v = self.voice(e); j = v.index(g[-1]); hi = v[j + 1].time if j + 1 < len(v) else float('inf')
        g[-1].time = max(e.time + .01, min(hi, e.time + beats))
        for x in g[1:-1]: x.time = min(x.time, g[-1].time)

    def put(self, e, d):
        def do():
            for k, v in d.items():
                if v is None: e.pars.pop(k, None)
                else: e.pars[k] = v
        self.keep(e, do)

    def change(self, op):
        """Applies one change. Returns the events it was about."""
        kind = op['op']
        if kind == 'tempo': self.info['tempo'] = num(float(op['value'])); return []
        if kind == 'part':
            for k, v in op['set'].items(): self.parts[op['part']][k] = v
            return []
        found = []
        for part, i in op['notes']: found.append(self.line(part)[i])
        if kind == 'add': return [self.add(found[0], op)]
        for e in found:
            if kind == 'delete': self.delete(e); continue
            if 'shift' in op: self.shift(e, op['shift'] / self.beat)
            if 'start' in op: self.shift(e, op['start'] / self.beat - e.time)
            if 'lasts' in op: self.end(e, op['lasts'] / self.beat)
            if 'longer' in op:
                g = self.group(e); self.end(e, (e.dur if e.kind == 'noteDur' else g[-1].time - e.time) + op['longer'] / self.beat)
            now = self.effective(e)
            if 'semitones' in op or 'freq' in op: self.pitch(e, now, op)
            if 'amp' in op: self.put(e, {'amp': num(op['amp']), **({'velocity': '64'} if op.get('velocity') else {})})
            if 'set' in op: self.put(e, op['set'])
        self.events.sort(key=lambda e: e.time)
        return [] if kind == 'delete' else found

    def pitch(self, e, now, op):
        own = next((now[p] for p in PITCH if p in now), None)
        old = None if own is None else 440 * 2 ** ((float(own) - 69) / 12) if 'keyNum' in now else float(own)
        if 'freq' in op: new = op['freq']
        elif old is None: raise ValueError('This note has no pitch of its own.')
        else: new = old * 2 ** (op['semitones'] / 12)
        key = 69 + 12 * __import__('math').log2(new / 440)
        whole = 'keyNum' in now and abs(key - round(key)) < .005
        d = {p: None for p in PITCH}
        d['keyNum' if whole else 'freq'] = str(round(key)) if whole else num(new)
        if old and 'freq0' in now: d['freq0'] = num(float(now['freq0']) * new / old)    # where a glide starts
        self.put(e, d)

    def delete(self, e):
        self.keep(e, lambda: self.cut(e))

    def cut(self, e):
        g = self.group(e); v = self.voice(e); i = v.index(e)
        gone = list(g)
        if e.kind == 'noteOn':
            after = next(iter(v[v.index(g[-1]) + 1:]), None)
            if g[-1].kind != 'noteOff' and after and after.kind == 'noteUpdate': after.kind = 'noteOn'
            before = next((x for x in reversed(v[:i]) if x.kind in ('noteOn', 'noteOff', 'noteDur')), None)
            if before and before.kind == 'noteOn':      # the one before ends where this began, as it did
                e.kind, e.pars = 'noteOff', {}; gone.remove(e)
        self.events = [x for x in self.events if not any(x is y for y in gone)]

    def add(self, like, op):
        pars = {k: v for k, v in self.effective(like).items() if k not in PITCH + ('freq0',) and self.base(like).get(k) != v}
        e = Event(max(0, op['start'] / self.beat), like.part, 'noteDur', max(.01, op['lasts'] / self.beat), None, {'freq': num(op['freq']), **pars})
        self.events.append(e); self.events.sort(key=lambda e: e.time)
        return e
