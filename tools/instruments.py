"""Instruments made of blocks: what the blocks are, and what they mean to the MusicKit.

An instrument is {'from': the one it was copied from, 'blocks': [{'id', 'kind', 'in': {input: block}, 'set': {setting: value}}]}.
A value is a number, or [a note's setting, the number to use without it]. A score carries its instruments
in a comment after its music, where other programs pass over them. instruments.m plays them.
"""
import json, math, re

COMMENT = re.compile(r'\n?/\* Instruments for MusicKit Score Viewer\s+(\{.*?\})\s*\*/\s*', re.S)
NAME = re.compile(r'[A-Z][A-Za-z0-9_]{0,30}')
MOST_BLOCKS, MOST = 40, 40


def note(label, default, lo, hi, *pars): return {'label': label, 'default': default, 'min': lo, 'max': hi, 'note': list(pars)}
def pick(label, default, **choices): return {'label': label, 'default': default, 'choices': choices}


# In the order of the page's menu.
KINDS = {
    'osc': {'label': 'Oscillator', 'about': 'Reads a waveform over and over. This is the sound you hear.',
            'in': {'level': 'level', 'pitch': 'pitch'},
            'set': {'wave': pick('waveform', 'waveform', waveform='the note’s waveform', m1Waveform='the note’s modulator waveform', sine='sine'),
                    'ratio': note('pitch ratio', ['cRatio', 1], 0, 64, 'cRatio', 'm1Ratio')}},
    'mosc': {'label': 'Modulating oscillator', 'about': 'An oscillator meant to bend another one’s pitch, very fast.',
             'in': {'level': 'level', 'pitch': 'pitch'},
             'set': {'wave': pick('waveform', 'm1Waveform', waveform='the note’s waveform', m1Waveform='the note’s modulator waveform', sine='sine'),
                     'ratio': note('pitch ratio', ['m1Ratio', 1], 0, 64, 'm1Ratio', 'cRatio')}},
    'noise': {'label': 'Noise', 'about': 'A steady hiss. Multiply it by an envelope to shape it.', 'in': {}, 'set': {}},
    'filter': {'label': 'Filter', 'about': 'Softens what is above its frequency, or below it.', 'in': {'input': 'input'},
               'set': {'keep': pick('keeps', 'low', low='low sounds', high='high sounds'),
                       'cut': note('frequency', 1000, .05, 20000), 'by': pick('counted in', 'hz', hz='hertz', pitch='times the note’s pitch')}},
    'loudness': {'label': 'Loudness envelope', 'about': 'The note’s loudness, rising and fading with its envelope. The note ends when this does.', 'in': {}, 'set': {}},
    'pitch': {'label': 'Pitch envelope', 'about': 'The note’s pitch, for the pitch input of an oscillator.', 'in': {}, 'set': {}},
    'depth': {'label': 'Brightness envelope', 'about': 'How far a modulating oscillator bends the pitch: its level. More is brighter.', 'in': {},
              'set': {'amount': note('amount', ['m1Ind', 2], 0, 50, 'm1Ind'), 'ratio': note('modulator’s pitch ratio', ['m1Ratio', 1], 0, 64, 'm1Ratio', 'cRatio')}},
    'env': {'label': 'Free envelope', 'about': 'Moves between two numbers, in the shape of one of the note’s envelopes.', 'in': {},
            'set': {'shape': pick('shape', 'ampEnv', ampEnv='loudness envelope', m1IndEnv='brightness envelope', freqEnv='pitch envelope'),
                    'low': note('from', 0, -1, 1), 'high': note('to', 1, -1, 1)}},
    'lfo': {'label': 'Slow wave', 'about': 'A slow sine, for vibrato or tremolo.', 'in': {},
            'set': {'speed': note('speed (Hz)', 5, .01, 200, 'svibFreq'), 'depth': note('depth', .01, 0, 1, 'svibAmp')}},
    'vibrato': {'label': 'Vibrato', 'about': 'Bends a pitch by a slow wave, by the same musical distance at any pitch.', 'in': {'pitch': 'pitch', 'by': 'slow wave'}, 'set': {}},
    'add': {'label': 'Add', 'about': 'Adds two signals. The first can be made quieter.', 'in': {'one': 'input 1', 'two': 'input 2'},
            'set': {'level': note('level of input 1', 1, -1, 1)}},
    'times': {'label': 'Multiply', 'about': 'Multiplies two signals: a sound by an envelope, or two sounds for a metallic ring.', 'in': {'one': 'input 1', 'two': 'input 2'}, 'set': {}},
    'fade': {'label': 'Crossfade', 'about': 'Goes from input 1 to input 2 as its control goes from 0 to 1.', 'in': {'one': 'input 1', 'two': 'input 2', 'by': 'control'}, 'set': {}},
    'level': {'label': 'Level', 'about': 'Makes a signal quieter.', 'in': {'input': 'input'}, 'set': {'level': note('level', .5, -1, 1)}},
    'steady': {'label': 'Steady number', 'about': 'Always the same value.', 'in': {}, 'set': {'value': note('value', .5, -1, 1)}},
    'out': {'label': 'Left and right output', 'about': 'What reaches this is what you hear.', 'in': {'input': 'input'},
            'set': {'bearing': note('left–right (°)', ['bearing', 0], -45, 45, 'bearing')}},
}


def block(id, kind, _set=None, **wires):
    return {'id': id, 'kind': kind, 'in': wires, 'set': {**{k: s['default'] for k, s in KINDS[kind]['set'].items()}, **(_set or {})}}


# The MusicKit's own instruments that can be copied. The order is that of its source.
STARTS = {
    'Fm1i': [block('pitch', 'pitch'), block('depth', 'depth'), block('mod', 'mosc', level='depth', pitch='pitch'), block('bend', 'add', one='mod', two='pitch'),
             block('loud', 'loudness'), block('osc', 'osc', level='loud', pitch='bend'), block('out', 'out', input='osc')],
    'Wave1i': [block('pitch', 'pitch'), block('loud', 'loudness'), block('osc', 'osc', {'ratio': 1}, level='loud', pitch='pitch'), block('out', 'out', input='osc')],
}
PLACES = {'Fm1i': [[30, 220], [30, 60], [224, 60], [418, 160], [418, 50], [612, 95], [806, 100]], 'Wave1i': [[30, 170], [30, 50], [224, 85], [418, 90]]}
for _n, _p in PLACES.items():
    for _b, _at in zip(STARTS[_n], _p): _b['at'] = _at


def check(all, taken=()):
    """Returns the instruments with only what belongs in them. Raises ValueError if they make no sense: they may come from anyone's file."""
    def want(ok, why):
        if not ok: raise ValueError(why)
    want(isinstance(all, dict) and len(all) <= MOST, 'The list of instruments can’t be read.')
    good = {}
    for name, inst in all.items():
        want(NAME.fullmatch(name) and name not in taken, f'An instrument can’t be called “{name[:40]}”.')
        blocks = inst.get('blocks') if isinstance(inst, dict) else None
        want(isinstance(blocks, list) and 0 < len(blocks) <= MOST_BLOCKS and all_dicts(blocks), f'The instrument {name} can’t be read, or has more than {MOST_BLOCKS} blocks.')
        ids = [b.get('id') for b in blocks]
        want(all_ids(ids) and len(set(ids)) == len(ids), f'The blocks of {name} can’t be told apart.')
        want([b.get('kind') for b in blocks].count('out') == 1, f'{name} needs one output.')
        outs = {b['id'] for b in blocks if b.get('kind') != 'out'}; new = []
        for b in blocks:
            want(isinstance(b.get('kind'), str) and b['kind'] in KINDS, f'{name} has a kind of block that this version doesn’t know.')
            k, wires, sets = KINDS[b['kind']], b.get('in', {}), b.get('set', {})
            want(isinstance(wires, dict) and isinstance(sets, dict), f'The instrument {name} can’t be read.')
            want(all_in(wires, k['in']) and all_in(wires.values(), outs), f'A wire in {name} doesn’t lead anywhere.')
            c = {}
            for s, d in k['set'].items():
                v = sets.get(s, d['default'])
                if 'choices' in d: want(isinstance(v, str) and v in d['choices'], f'{name}: {k["label"]} can’t have that {d["label"]}.')
                else:
                    x = v[1] if isinstance(v, list) and len(v) == 2 and v[0] in d['note'] else v
                    want(type(x) in (int, float) and math.isfinite(x) and d['min'] <= x <= d['max'], f'{name}: the {d["label"]} of {k["label"]} should be from {d["min"]} to {d["max"]}.')
                c[s] = v
            at = b.get('at')        # its place on the page
            want(at is None or isinstance(at, list) and len(at) == 2 and all_places(at), f'The instrument {name} can’t be read.')
            new.append({'id': b['id'], 'kind': b['kind'], 'in': dict(wires), 'set': c, **({'at': at} if at else {})})
        good[name] = {'from': inst['from'] if inst.get('from') in STARTS else '', 'blocks': new}
    return good


def all_dicts(x): return all(isinstance(b, dict) for b in x)
def all_ids(x): return all(isinstance(i, str) and re.fullmatch(r'[a-z][a-z0-9]{0,15}', i) for i in x)
def all_places(x): return all(type(i) is int and -9999 < i < 9999 for i in x)
def all_in(x, y): return all(isinstance(i, str) and i in y for i in x)


def order(blocks):
    """The blocks in the order to run them: each after what it hears. In a loop, one block has to go
    first and hears the others a moment late (16 samples).."""
    left, done = list(blocks), []
    hears = {b['id']: set(b['in'].values()) for b in blocks}

    def before(i):
        seen, todo = set(), [i]
        while todo:
            for x in hears[todo.pop()]:
                if x not in seen and x in names: seen.add(x); todo.append(x)
        return seen
    while left:
        names = {b['id'] for b in left}
        b = next((b for b in left if not hears[b['id']] & names), None) or next(b for b in left if all(b['id'] in before(x) for x in before(b['id'])))
        left.remove(b); done.append(b)
    return done


def units(blocks):
    """The unit generators that do what the blocks say."""
    out = []
    def add(id, ug, ins=(), **more): out.append({'id': id, 'ug': ug, 'in': dict(ins), **more})
    for b in order(blocks):
        i, k, w, s = b['id'], b['kind'], {p: b['in'].get(p, '') for p in KINDS[b['kind']]['in']}, b['set']
        if k in ('osc', 'mosc'):
            add(i, 'Oscgafi' if k == 'osc' else 'Oscgaf', {'AmpInput': w['level'], 'IncInput': w['pitch']}, wave=s['wave'], ratio=s['ratio'], phase=['phase' if k == 'osc' else 'm1Phase', 0])
        elif k == 'loudness':
            add(i, 'Asymp', env='ampEnv', **{'from': ['amp0', 0]}, to=['amp', .1], attack=['ampAtt', None], release=['ampRel', None], velocity=['velocity', 64], sensitivity=['velocitySensitivity', .5], ends=True)
        elif k == 'pitch':
            add(i, 'Asymp', env='freqEnv', **{'from': ['freq0', 0]}, to=['freq', 440], attack=['freqAtt', None], release=['freqRel', None], bend=['pitchBend', None], bendMost=['pitchBendSensitivity', 3])
        elif k == 'depth':
            add(i, 'Asymp', env='m1IndEnv', **{'from': ['m1Ind0', 0]}, to=s['amount'], times=[s['ratio'], ['freq', 440], ['bright', 1]], bright=['bright', 1], attack=['m1IndAtt', None], release=['m1IndRel', None])
        elif k == 'env':
            short = {'ampEnv': 'amp', 'm1IndEnv': 'm1Ind', 'freqEnv': 'freq'}[s['shape']]
            add(i, 'Asymp', env=s['shape'], **{'from': s['low']}, to=s['high'], attack=[short + 'Att', None], release=[short + 'Rel', None])
        elif k == 'noise': add(i, 'Unoise')
        elif k == 'filter':
            cut = {'cutoff': s['cut'], **({'times': ['freq', 440]} if s['by'] == 'pitch' else {})}
            if s['keep'] == 'low': add(i, 'Onepole', {'Input': w['input']}, **cut)
            else: add(i + '.a', 'Onezero', {'Input': w['input']}, **cut); add(i, 'Onepole', {'Input': i + '.a'}, high=True, **cut)
        elif k == 'lfo': add(i, 'Oscg', freq=s['speed'], amp=s['depth'])
        elif k == 'vibrato': add(i, 'Mul1add2', {'Input1': w['pitch'], 'Input2': w['pitch'], 'Input3': w['by']})
        elif k == 'add': add(i, 'Scl1add2', {'Input1': w['one'], 'Input2': w['two']}, scale=s['level'])
        elif k == 'times': add(i, 'Mul2', {'Input1': w['one'], 'Input2': w['two']})
        elif k == 'fade': add(i, 'Interp', {'Input1': w['one'], 'Input2': w['two'], 'InterpInput': w['by']})
        elif k == 'level': add(i, 'Scale', {'Input': w['input']}, scale=s['level'])
        elif k == 'steady': add(i, 'Constant', value=s['value'])
        elif k == 'out': add(i, 'Out2sum', {'Input': w['input']}, bearing=s['bearing'])
    osc = [u['id'] for u in out if u['ug'].startswith('Oscgaf')]
    return {'blocks': out, **({'reference': osc[-1]} if osc else {})}     # pitches are counted in this one's units


def graph(inst):
    """How the page draws it, in the form that build.graph gives for the MusicKit's own."""
    blocks = order(inst['blocks']); at = {b['id']: i for i, b in enumerate(blocks)}
    shapes = {'loudness': 'ampEnv', 'pitch': 'freqEnv', 'depth': 'm1IndEnv'}
    out = []
    for b in blocks:
        par = shapes.get(b['kind']) or b['set'].get('shape') or b['set'].get('wave')
        out.append({'ug': [u['ug'] for u in units([b])['blocks']][-1], 'role': KINDS[b['kind']]['label'], **({'par': par} if par and par != 'sine' else {})})
    wires = [[at[w], at[b['id']], KINDS[b['kind']]['in'][p], int(at[w] >= at[b['id']])] for b in blocks for p, w in b['in'].items()]
    start = f' It began as a copy of {inst["from"]}.' if inst['from'] else ''
    return {'blocks': out, 'wires': wires, 'about': f'Made in the instrument editor, and kept in this score.{start}'}


def change(all, op, score, taken=()):
    """Puts an instrument in the score, under a new name if 'was' gives its old one, or removes it. Its parts follow."""
    name, was, all = op['name'], op.get('was'), dict(all)
    if op.get('blocks') is None:
        gone = all.pop(name); to = {name: gone['from'] or 'Fm1i'}
    else:
        if name != was and name in all: raise ValueError(f'This score already has an instrument called {name}.')
        made = check({name: {'from': op.get('from'), 'blocks': op['blocks']}}, taken)
        all = check({**{name if n == was else n: made[name] if n == was else i for n, i in all.items()}, **made}, taken); to = {was: name}
    for p in score.parts.values():
        n = p.get('synthPatch', '').strip('"')
        if n in to: p['synthPatch'] = f'"{to[n]}"'
    return all


def take(text, taken=()):
    """Splits a score's text into the score and its instruments."""
    m = COMMENT.search(text)
    if not m: return text, {}
    try: found = json.loads(m[1])
    except ValueError: raise ValueError('The instruments in this score can’t be read.')
    return text[:m.start()] + text[m.end():], check(found, taken)


def put(text, all):
    return text + (f'\n/* Instruments for MusicKit Score Viewer\n{json.dumps(all, separators=(",", ":"))}\n*/\n' if all else '')
