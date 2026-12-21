#!/usr/bin/env python3
"""Tests the instrument editor's side of the engine: python3 tools/test_instruments.py [MusicKit folder]

A copy of each instrument, made of blocks, must sound exactly like the MusicKit's own in every example
that uses it. Every kind of block must play, and an instrument that makes no sense must be refused.
"""
import copy, glob, os, re, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import editor, instruments as I


def sound(kit, text, own):
    """The samples, without the file's own dates."""
    m4a = kit.read(text, True, own)[2]
    return m4a[m4a.index(b'mdat'):]


def main():
    with tempfile.TemporaryDirectory() as tmp:
        kit = editor.MusicKit(os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else None, tmp); bad = 0
        own = I.check({'My' + k: {'from': k, 'blocks': b} for k, b in I.STARTS.items()})
        assert I.take(I.put('x;\n', own)) == ('x;\n', own)
        for path in sorted(glob.glob(kit.scores + '/*.score')):
            with open(path, encoding='latin-1') as f: text = f.read()
            mine = re.sub('"(%s)"' % '|'.join(I.STARTS), r'"My\1"', text)
            if mine == text: continue
            same = sound(kit, text, None) == sound(kit, mine, own); bad += not same
            print(os.path.basename(path)[:-6], 'sounds the same' if same else 'SOUNDS DIFFERENT')

        score = 'part p;\np synthPatch:"X" synthPatchCount:2;\nBEGIN;\np (.3) freq:300, amp:.1;\nt .2;\np (.3) freq:400, amp:.1;\nEND;\n'
        for kind, k in I.KINDS.items():
            for choice in [{}] + [{s: c} for s, d in k['set'].items() for c in d.get('choices', ())]:
                b = copy.deepcopy(I.STARTS['Wave1i'])
                if kind != 'out':
                    b += [I.block('new', kind, choice, **{p: ('osc', 'loud', 'pitch')[i] for i, p in enumerate(k['in'])}), I.block('sum', 'add', {'level': .1}, one='new', two='osc')]
                    next(x for x in b if x['kind'] == 'out')['in'] = {'input': 'sum'}
                kit.read(score, True, I.check({'X': {'from': '', 'blocks': b}}))
        print(len(I.KINDS), 'kinds of block play')

        def refused(name, spoil):
            b = copy.deepcopy(I.STARTS['Fm1i']); spoil(b)
            try: I.check({name: {'from': 'Fm1i', 'blocks': b}}, {'Fm1i'})
            except ValueError: return True
        wrong = [('Fm1i', lambda b: 0), ('a b', lambda b: 0), ('X*/', lambda b: 0), ('X', lambda b: b.pop()), ('X', lambda b: b.extend(b * 9)),
                 *(('X', lambda b, i=i, k=k, v=v: b[i].update({k: v})) for i, k, v in [(0, 'kind', 'none'), (0, 'kind', []), (0, 'id', 'osc'), (0, 'id', 'O"'), (2, 'in', {'level': 'none'}),
                   (2, 'in', {'none': 'loud'}), (2, 'in', {'level': 'out'}), (2, 'in', []), (5, 'set', {'ratio': 99}), (5, 'set', {'ratio': float('nan')}), (5, 'set', {'ratio': ['none', 1]}), (5, 'set', {'wave': 'none'}), (5, 'at', [1, 'x'])])]
        got = sum(1 for n, f in wrong if refused(n, f)); bad += got != len(wrong)
        print(f'{got} of {len(wrong)} wrong instruments refused')
    sys.exit(bool(bad))


if __name__ == '__main__':
    main()
