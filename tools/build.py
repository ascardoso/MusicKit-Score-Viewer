#!/usr/bin/env python3
"""Makes the viewer's data and sound from MusicKit scorefiles.

    python3 tools/build.py <MusicKit folder> [score names...]
    python3 tools/build.py <MusicKit folder> --engine

The folder is the one that holds native.mk, with the player already built
(make -f native.mk). For each score this performs it with a version of playscore that
also writes down the notes and how the instruments are wired (scoredump.m), then
writes data/<score>.js and audio/<score>.m4a. With no names it does every score whose file allows copying.
With --engine it makes engine/scoredump instead, the program that the editor runs.
"""
import collections, glob, json, os, re, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NO_TAG = 2147483647
DUR, ON, OFF, UPDATE = range(4)
INPUTS = {'aina', 'ainf', 'ainp', 'ainv', 'i1adr', 'i2adr', 'i3adr', 'iadr'}

# What each block does, in the order the instrument's source creates them, and the note
# parameter that sets it. From Frameworks/MKSynthPatches.
VIB = {'Oscg': ('Steady vibrato', None), 'Snoise': ('Random vibrato', None), 'Onepole': ('Smooths the random vibrato', None),
       'Add2': ('Adds the two vibratos', None)}
PITCH, VPITCH = ('Pitch envelope', 'freqEnv'), ('Adds vibrato to the pitch', None)
AMP, OUT = ('Loudness envelope', 'ampEnv'), ('Left and right output', None)
OSC = ('Sounding oscillator', 'waveform')
FM1 = [('Brightness envelope', 'm1IndEnv'), ('Modulating oscillator', 'm1Waveform'), ('Adds modulation to the pitch', None), AMP, OSC, OUT]
FM2 = [('Second modulator’s envelope', 'm2IndEnv'), ('Second modulating oscillator', 'm2Waveform'), ('Adds its modulation to the pitch', None),
       ('First modulator’s envelope', 'm1IndEnv'), ('First modulating oscillator', 'm1Waveform'), ('Adds its modulation to the pitch', None), AMP, OSC, OUT]
NOISE = [('Noise', None), ('Noise amount', 'noiseAmpEnv'), ('Noise times its envelope', None), ('Adds noise to the pitch', None)]
WAVE = [AMP, OSC, OUT]
WAVE2 = [AMP, ('Oscillator, first waveform', None), ('Oscillator, second waveform', None), ('Crossfade envelope', 'waveformEnv'),
         ('Crossfades the two waveforms', None), OUT]
CORE = {'Fm1i': FM1, 'Fm1vi': FM1, 'DBFm1vi': FM1, 'Fm2cvi': FM2, 'Fm2cnvi': NOISE + FM2, 'Wave1i': WAVE, 'Wave1vi': WAVE,
        'DBWave1vi': WAVE, 'DBWave2vi': WAVE2}
WHOLE = {'Pluck': [('Softens the noise burst', None), ('Lets the burst in, then closes the loop', None), ('String damping', None), OUT,
                   ('Length of the string', None), ('Fine tuning', None)],
         'Shape': [PITCH, ('Input level envelope', 'm1IndEnv'), ('Oscillator', 'waveform'), ('Waveshaping table', 'm1Waveform'), AMP,
                   ('Shaped sound times loudness', None), OUT]}
ABOUT = {
    'Pluck': 'A plucked string (Karplus–Strong). A short burst of noise goes round a loop whose length sets the pitch, and dies away as the loop filters it.',
    'Fm1i': 'Frequency modulation: one oscillator bends the pitch of another very fast, which makes its tone brighter.',
    'Fm1vi': 'Frequency modulation with one modulating oscillator, and vibrato.',
    'DBFm1vi': 'Frequency modulation with vibrato, whose waveforms come from the MusicKit’s library of instrument tones.',
    'Fm2cvi': 'Frequency modulation in a chain: one oscillator modulates a second, which modulates the one you hear.',
    'Fm2cnvi': 'A chain of two modulating oscillators, with noise added to the pitch.',
    'Wave1i': 'A single oscillator that reads a waveform, with loudness and pitch envelopes.',
    'Wave1vi': 'A single oscillator that reads a waveform, with vibrato.',
    'DBWave1vi': 'A single oscillator with vibrato, whose waveform comes from the MusicKit’s library of instrument tones.',
    'DBWave2vi': 'Two oscillators that crossfade from one waveform to the other during a note, with vibrato.',
    'Shape': 'Waveshaping: an oscillator’s level decides how strongly a table bends its wave, so louder input sounds brighter.'}


def run(*cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode:
        sys.exit(f'{cmd[0]} failed:\n{r.stdout}{r.stderr}')
    return r


def build_dumper(mk, tmp, built=None, clang=('clang',)):
    b, f = built or f'{mk}/build/native', f'{mk}/Frameworks'
    if not os.path.exists(f'{b}/playscore'):
        sys.exit(f'Build the player first: cd "{mk}" && make -f native.mk')
    flags = ['-O2', '-fno-objc-arc', '-fno-strict-aliasing', '-w', '-Wno-int-conversion', '-DHAVE_CONFIG_H', f'-ffile-prefix-map={mk}/='] + [
        f'-I{d}' for d in (f'{b}/include', f'{b}/gen', f'{f}/MKDSP_Native', f'{f}/PlatformDependent/MKPerformSndMIDI_MacOSX',
                           f'{b}/include/SndKit', f'{f}/MusicKit')]
    run(*clang, *flags, '-std=gnu89', '-DMKSetUGAddressArg=realSetUGAddressArg', '-DMKSetUGAddressArgToInt=realSetUGAddressArgToInt',
        '-c', f'{f}/MusicKit/MKUnitGenerator.m', '-o', f'{tmp}/ug.o')
    run(*clang, *flags, '-std=gnu99', '-c', f'{ROOT}/tools/scoredump.m', '-o', f'{tmp}/dump.o')
    run(*clang, *flags, '-std=gnu99', '-c', f'{ROOT}/tools/instruments.m', '-o', f'{tmp}/instruments.o')
    objs = [o for o in glob.glob(f'{b}/obj/*.o') if os.path.basename(o) not in ('MKUnitGenerator.o', 'livetest.o', 'playpart_main.o', 'mixscorefiles_main.o')]
    libs = [x for l in 'Cocoa AudioToolbox CoreAudio AudioUnit CoreMIDI CoreAudioKit Accelerate'.split() for x in ('-framework', l)]
    if built: objs = needed(objs, f, b, tmp)
    run(*clang, '-o', f'{tmp}/scoredump', *objs, f'{tmp}/ug.o', f'{tmp}/dump.o', f'{tmp}/instruments.o', *libs)
    return f'{tmp}/scoredump'


def needed(objs, f, b, tmp):
    """For the engine that is given to others, leaves out what playing a score never uses. Some of that has
    terms of its own, such as Apple's. The linker takes from the library only what is called, so instruments,
    which are looked up by name, and categories, which it would miss, are named in full."""
    named = {os.path.basename(x)[:-2] for d in (f'{f}/MKSynthPatches', f'{f}/MKUnitGenerators', f'{b}/gen') for x in glob.glob(f'{d}/*.m')} | {'playscore_main'}
    whole = [o for o in objs if os.path.basename(o)[:-2] in named or b'__objc_catlist' in open(o, 'rb').read()]
    run('ar', 'rcs', f'{tmp}/rest.a', *(o for o in objs if o not in whole))
    return [*whole, f'{tmp}/rest.a']


def build_engine(mk):
    """Makes engine/scoredump, which the editor runs, for Apple silicon and Intel Macs."""
    os.makedirs(f'{ROOT}/engine', exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        made = []
        for arch in ('arm64', 'x86_64'):
            b, clang = f'{tmp}/{arch}', ('clang', '-arch', arch, '-mmacosx-version-min=11.0')
            run('make', f'-j{os.cpu_count()}', '-f', 'native.mk', f'B={b}', 'CC=' + ' '.join(clang), f'{b}/playscore', cwd=mk)
            made.append(build_dumper(mk, b, b, clang))
        run('lipo', '-create', *made, '-output', f'{ROOT}/engine/scoredump')
        run('strip', f'{ROOT}/engine/scoredump')
        run('codesign', '--force', '--sign', '-', '--identifier', 'scoredump', f'{ROOT}/engine/scoredump')


def graph(patch):
    """Blocks in running order, and wires. Memory is reused, so a wire comes from the last block
    that wrote it: earlier in the same pass, or else late in the previous one (feedback)."""
    ugs = sorted((e for e in patch['elements'] if 'order' in e), key=lambda e: e['order'])
    kinds = [re.sub('UG.*', '', e['cls']) for e in ugs]
    wires, noise = [], False
    for k, e in enumerate(ugs):
        for arg, mem in e['args']:
            if arg not in INPUTS:
                continue
            if mem in ('', 'zero', 'sink'):
                return None     # not in a sounding state: another note shows it better
            src = next((j for j in list(range(k))[::-1] + list(range(k, len(ugs)))[::-1]
                        if ['aout', mem] in ugs[j]['args']), None)
            if src is None:
                noise = True
            wires.append([len(ugs) if src is None else src, k, arg, int(src is not None and src >= k)])
    cls = patch['cls']
    if cls in WHOLE:
        order = {id(e): i for i, e in enumerate(e for e in patch['elements'] if 'order' in e)}
        roles = [WHOLE[cls][order[id(e)]] for e in ugs]
        if cls == 'Pluck':      # these two run in another order than they are created in
            byKind = dict(zip(['Onepole', 'Dswitcht', 'Onezero', 'Out2sum', 'Delay', 'Allpass1'], WHOLE[cls]))
            roles = [byKind[k] for k in kinds]
    else:
        n = len(ugs) - len(CORE[cls])
        roles = [VIB.get(k) or (PITCH if k.startswith('Asymp') else VPITCH) for k in kinds[:n]] + CORE[cls]
    blocks = [{'ug': k, 'role': r[0], **({'par': r[1]} if r[1] else {})} for k, r in zip(kinds, roles)]
    if noise:
        assert cls == 'Pluck', cls
        blocks.append({'ug': 'Unoise', 'role': 'Noise, shared by all strings'})
    return {'cls': cls, 'blocks': blocks, 'wires': wires}


def num(v):
    return float(f'{v:.5g}') if isinstance(v, float) else v


def convert(name, lines, text, seconds=None, places=False):
    """With places, each note also says which of its part's events it is, for editing."""
    info, parts, objects, patches = {}, [], {}, collections.defaultdict(collections.Counter)
    for l in lines:
        t = l.pop('t')
        if t == 'score': info = l['info']
        elif t == 'part': parts.append({'name': l['name'], 'info': l['info'], 'raw': []})
        elif t == 'note': parts[-1]['raw'].append(l)
        elif t == 'object': objects[l['id']] = l
        elif l['cls'].startswith('BlockPatch_'): pass     # made in the instrument editor, which knows how it is wired
        else:
            g = graph(l)
            if g: patches[l['cls']][json.dumps(g)] += 1
    beat = 60 / info.get('tempo', 60)
    if seconds is None:     # not performed: until the last note ends, and a little more
        seconds = 1 + beat * max([r['time'] + (r['dur'] or 0) for p in parts for r in p['raw']], default=0)
    tables, parsets = {}, {}

    def table(ref):
        o = dict(objects[ref[1:]]); o.pop('id')
        if o['kind'] == 'env': o['pts'] = [[num(float(x)) for x in p] for p in o['pts']]
        else: o['pts'] = [round(float(x), 3) for x in o['pts'][::2]]; o.pop('partials', None)
        return tables.setdefault(json.dumps(o, sort_keys=True), len(tables))

    def parset(p):
        q = {k: ({'table': table(v)} if isinstance(v, str) and v.startswith('@') else num(v)) for k, v in sorted(p.items())
             if not k.startswith('control')}
        return parsets.setdefault(json.dumps(q), len(parsets))

    out = []
    for part in parts:
        base = {k: v for k, v in part['info'].items() if k not in ('synthPatch', 'synthPatchCount')}
        tags, live, notes = {}, {}, []

        def close(tag, t, off=None):
            n = live.pop(tag, None)
            if n:
                n[1] = min(n[1], t)
                if off is not None: n[5][1] = off

        for at, r in enumerate(part['raw']):
            t, tag, p, kind = r['time'] * beat, r['tag'], dict(r['pars']), r['type']
            if r['freq'] is not None: p['freq'] = r['freq']
            tagged = tag != NO_TAG
            if kind == UPDATE and not tagged:
                base.update(p); continue
            if kind == OFF:
                close(tag, t, at); continue
            if kind == UPDATE and tag not in live:
                tags.setdefault(tag, {}).update(p); continue
            if kind == UPDATE and 'freq' not in p:
                tags[tag].update(p); continue
            if kind not in (DUR, ON, UPDATE): continue
            old = live.get(tag) if tagged else None
            end = old[2] if old and kind == UPDATE else t + r['dur'] * beat if kind == DUR else seconds
            if tagged:
                close(tag, t)
                tags[tag] = {**base, **tags.get(tag, {}), **p}
            eff = tags[tag] if tagged else {**base, **p}
            if 'freq' not in eff: continue
            n = [t, end, end, dict(eff), int(bool(old)), [at, at if kind == DUR else None]]
            if tagged: live[tag] = n
            notes.append(n)
        if not notes: continue
        rows = []
        for t0, t1, _, p, slur, place in notes:
            f = p.pop('freq'); p.pop('keyNum', None)
            amp = p.get('amp', 0.1) * (p['velocity'] / 64 if 'velocity' in p else 1)
            rows.append([round(t0, 3), round(min(t1, seconds), 3), num(float(f)), num(float(amp)), parset(p)] + ([place] if places else []))
        out.append({'name': part['name'], 'patch': part['info'].get('synthPatch', ''), 'voices': part['info'].get('synthPatchCount'), 'notes': rows})
    graphs = {c: json.loads(n.most_common(1)[0][0]) for c, n in patches.items()}
    m = re.search(r'/\*(.*?)\*/', text, re.S)
    about = '\n'.join(l.strip() for l in m[1].strip().splitlines()) if m else ''
    about = re.sub(r'\n{3,}', '\n\n', about)
    return {'name': name, 'tempo': info.get('tempo', 60), 'seconds': round(seconds, 2), 'about': about, 'parts': out,
            'graphs': {c: {'blocks': g['blocks'], 'wires': g['wires'], 'about': ABOUT[c]} for c, g in graphs.items()},
            'tables': [json.loads(t) for t in tables], 'pars': [json.loads(p) for p in parsets]}


# Only scores that say so may be given away with the viewer.
ALLOWED = re.compile(r'feel\s+free\s+to\s+copy', re.I)


def main():
    if len(sys.argv) < 2: sys.exit(__doc__)
    mk = os.path.abspath(sys.argv[1]); only = sys.argv[2:]
    if only == ['--engine']: return build_engine(mk)
    for d in ('data', 'audio', 'scores'): os.makedirs(f'{ROOT}/{d}', exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        dumper = build_dumper(mk, tmp)
        for path in sorted(glob.glob(f'{mk}/Music/Scorefiles/*.score')):
            name = os.path.basename(path)[:-6]
            with open(path, encoding='latin-1') as f: text = f.read()
            if name not in only if only else not ALLOWED.search(text): continue
            run(dumper, '-w', f'{tmp}/s', path, env={**os.environ, 'SCOREDUMP': f'{tmp}/s.jsonl'})
            run('afconvert', '-f', 'm4af', '-d', 'aac', f'{tmp}/s.snd', f'{ROOT}/audio/{name}.m4a')
            secs = float(re.search(r'duration: ([\d.]+)', run('afinfo', f'{ROOT}/audio/{name}.m4a').stdout)[1])
            with open(f'{tmp}/s.jsonl') as f: lines = [json.loads(l) for l in f]
            s = convert(name, lines, text, secs)
            with open(f'{ROOT}/data/{name}.js', 'w') as f:
                f.write('SCORE(' + json.dumps(s, ensure_ascii=False, separators=(',', ':')) + ');\n')
            shutil.copyfile(path, f'{ROOT}/scores/{name}.score')
            print(f"{name}: {len(s['parts'])} parts, {sum(len(p['notes']) for p in s['parts'])} notes, {secs:.0f} s")
    index = []
    for f in sorted(glob.glob(f'{ROOT}/data/*.js'), key=lambda f: [int(x) if x.isdigit() else x.lower() for x in re.split(r'(\d+)', os.path.basename(f))]):
        if os.path.basename(f) == 'index.js': continue
        s = json.loads(open(f).read()[6:-3])
        index.append([s['name'], s['seconds'], len(s['parts'])])
    with open(f'{ROOT}/data/index.js', 'w') as f:
        f.write('SCORES=' + json.dumps(index, separators=(',', ':')) + ';\n')


if __name__ == '__main__':
    main()
