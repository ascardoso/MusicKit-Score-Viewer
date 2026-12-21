#!/usr/bin/env python3
"""Runs Score Viewer with editing: shows the page, and lets the MusicKit read and play changed scores.

    python3 tools/editor.py [MusicKit folder]

Then open http://localhost:8766/. This runs the MusicKit engine in the engine folder. To use another
MusicKit, give the folder that holds its native.mk, with the player built (make -f native.mk).
It answers this computer only, and changes no files: the page saves scores through the browser.
"""
import base64, glob, http.server, json, os, re, socket, subprocess, sys, tempfile, threading, time
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build, instruments
from scoretext import Event, Score

PORT = int(os.environ.get('PORT', 8766))
HOSTS = {f'localhost:{PORT}', f'127.0.0.1:{PORT}'}
PUBLIC = re.compile(r'/(index\.html)?$|/(data|audio)/[\w.-]+$')
LIMIT = 20_000_000


BLOCKED = ('macOS stopped the MusicKit engine, probably because it was downloaded. To allow it, open System Settings > '
           'Privacy & Security, find the message about “scoredump” and click Allow Anyway. Then try again.')


class Trouble(Exception):
    """Something to tell the person, in words."""


class MusicKit:
    def __init__(self, folder, tmp):
        self.scores, self.tmp = f'{build.ROOT}/scores', tmp
        self.tool = build.build_dumper(folder, tmp) if folder else f'{build.ROOT}/engine/scoredump'

    def read(self, text, sound=False, own=None):
        """Returns the score's contents, its plain text, and its sound if asked for."""
        with tempfile.TemporaryDirectory(dir=self.tmp) as d:
            with open(f'{d}/score.score', 'w', encoding='latin-1', newline='') as f: f.write(text)
            made = {}
            if own:
                with open(f'{d}/instruments', 'w') as f: json.dump({n: instruments.units(i['blocks']) for n, i in own.items()}, f)
                made = {'INSTRUMENTS': f'{d}/instruments'}
            env = {**os.environ, **made, 'SCOREDUMP': f'{d}/dump', 'SCOREFLAT': f'{d}/flat.score', **({} if sound else {'SCOREONLY': '1'})}
            try: r = subprocess.run([self.tool, '-w', f'{d}/s', f'{d}/score.score'], capture_output=True, env=env, cwd=d, timeout=300)
            except subprocess.TimeoutExpired: raise Trouble('The MusicKit took more than five minutes over this score, so it was stopped.')
            except OSError: raise Trouble('The MusicKit engine can’t run on this computer. It needs a Mac with macOS 11 or later.')
            if r.returncode == -9: raise Trouble(BLOCKED)
            said = r.stdout.decode('latin-1') + r.stderr.decode('latin-1')
            wrong = re.findall(r'score\.score, pg \d+, (line \d+: .*)', said)
            if wrong: raise Trouble('The MusicKit can’t read this score.\n\n' + '\n'.join(wrong[:5]))
            broken = re.search(r'^instrument: (.*)', said, re.M)
            if broken: raise Trouble(f'The MusicKit can’t build an instrument of this score: {broken[1]}.')
            missing = re.search(r'MKSynthPatch (\S+) cannot be loaded', said)
            if missing: raise Trouble(f'This score uses an instrument, {missing[1]}, that the MusicKit doesn’t have.')
            if not os.path.exists(f'{d}/flat.score'): raise Trouble('The MusicKit can’t read this score.')
            with open(f'{d}/dump') as f: lines = [json.loads(l) for l in f]
            with open(f'{d}/flat.score', encoding='latin-1') as f: flat = f.read()
            if not any(l['t'] == 'note' for l in lines): raise Trouble('This score has no notes.')
            if not sound: return lines, flat, None, None
            if r.returncode or not os.path.exists(f'{d}/s.snd'): raise Trouble('The MusicKit could not play this score.\n\n' + said[-400:])
            subprocess.run(['afconvert', '-f', 'm4af', '-d', 'aac', f'{d}/s.snd', f'{d}/s.m4a'], check=True, capture_output=True)
            info = subprocess.run(['afinfo', f'{d}/s.m4a'], check=True, capture_output=True, text=True).stdout
            with open(f'{d}/s.m4a', 'rb') as f: return lines, flat, f.read(), float(re.search(r'duration: ([\d.]+)', info)[1])

    def show(self, name, text, sound=False):
        """What the page needs: the notes, and the text it keeps and saves."""
        text, own = self.split(text)
        lines, flat, audio, seconds = self.read(text, sound, own)
        about = re.match(r'\s*/\*(.*?)\*/', text, re.S)
        score = Score(flat, about[1] if about else '')
        s = build.convert(name, lines, text, seconds, places=True)
        if not s['parts']: raise Trouble('This score has no notes with a pitch, so there is nothing to show.')
        s.update(text=instruments.put(score.text(), own), instruments=own, own={n: instruments.graph(i) for n, i in own.items()},
                 defs={k: v[0] for k, v in score.defs.items()})
        if audio: s['audio'] = base64.b64encode(audio).decode()
        return s

    @staticmethod
    def split(text):
        try: return instruments.take(text, build.ABOUT)
        except ValueError as e: raise Trouble(str(e))

    def attempt(self, q):
        """One note of the score, played by an instrument that is still being made."""
        text, own = self.split(q['text'])
        try: made = instruments.check({'Trial': q['instrument']})
        except ValueError as e: raise Trouble(str(e))
        score = Score(text); note = score.line(q['part'])[int(q['at'])]
        pars = {k: v for k, v in score.effective(note).items() if k not in ('synthPatch', 'synthPatchCount')}
        rate = score.info.get('samplingRate')
        short = Score('part trial; BEGIN; END;')
        short.info = {**({'samplingRate': rate} if rate else {}), 'tempo': '60'}
        short.parts, short.defs = {'trial': {'synthPatch': '"Trial"', 'synthPatchCount': '1'}}, score.defs
        short.events = [Event(0, 'trial', 'noteDur', min(4, max(.3, float(q['lasts']))), None, pars)]
        _, _, audio, _ = self.read(short.text(), True, made)
        return {'audio': base64.b64encode(audio).decode()}

    def answer(self, what, q):
        name = str(q.get('name', 'Score'))
        if what == 'example':
            if not re.fullmatch(r'\w+', name): raise Trouble('No such score.')
            with open(f'{self.scores}/{name}.score', encoding='latin-1') as f: return self.show(name, f.read())
        if what in ('open', 'play'): return self.show(name, q['text'], sound=True)
        if what == 'change':
            text, own = self.split(q['text'])
            score = Score(text)
            try:
                about = []
                for op in q['ops']:
                    if op['op'] == 'instrument': own = instruments.change(own, op, score, build.ABOUT)
                    else: about += score.change(op)
            except (ValueError, KeyError, IndexError, TypeError) as e:
                raise Trouble(str(e) if type(e) is ValueError else 'That change doesn’t fit this score.')
            at = [[e.part, next(i for i, x in enumerate(score.line(e.part)) if x is e)] for e in about if any(e is x for x in score.events)]
            return {**self.show(name, instruments.put(score.text(), own)), 'changed': at}
        if what == 'try': return self.attempt(q)
        raise Trouble('Unknown request.')


def files():
    return {p: os.stat(p).st_mtime for p in glob.glob(f'{build.ROOT}/tools/*.py')}


class Updated(Exception):
    """This program's files have changed, so it should start again."""


class Server(http.server.ThreadingHTTPServer):
    """Before taking a request, sees whether this program was updated. The one that starts in its place takes
    over the port and the request that is waiting, so nobody notices."""
    started, working, lock = files(), 0, threading.Lock()

    def get_request(self):
        now = files()
        if now != self.started and not self.working and time.time() - max(now.values()) > 2: raise Updated     # not in the middle of an update
        return super().get_request()

    def work(self, n):
        with self.lock: self.working += n


class Handler(http.server.SimpleHTTPRequestHandler):
    kit, busy = None, False

    def __init__(self, *a): super().__init__(*a, directory=build.ROOT)
    def log_message(self, *a): pass

    def end_headers(self):
        self.send_header('Cache-Control', 'no-cache')
        super().end_headers()

    def mine(self):
        """Other web pages must not be able to use this."""
        ok = self.headers.get('Host') in HOSTS and self.headers.get('Origin', 'http://localhost:%d' % PORT).removeprefix('http://') in HOSTS
        if not ok: self.send_error(403)
        return ok

    def handle_one_request(self):
        try: super().handle_one_request()
        finally:
            if self.busy: self.server.work(-1); self.busy = False

    def parse_request(self):
        self.busy = True; self.server.work(1)
        return super().parse_request()

    def do_GET(self):
        if not self.mine(): return
        path = self.path.split('?')[0]
        if path == '/can-edit': return self.reply({'patches': sorted(build.ABOUT), 'kinds': instruments.KINDS, 'starts': instruments.STARTS})
        if not PUBLIC.match(path): return self.send_error(404)
        super().do_GET()

    def do_HEAD(self): self.send_error(405)

    def do_POST(self):
        if not self.mine() or self.headers.get('Content-Type') != 'application/json': return
        n = int(self.headers.get('Content-Length') or 0)
        if n > LIMIT: return self.reply({'trouble': 'This score is too large.'}, 413)
        try: self.reply(self.kit.answer(self.path.strip('/'), json.loads(self.rfile.read(n))))
        except ConnectionError: pass        # the page was closed before its answer was ready
        except Trouble as e: self.reply({'trouble': str(e)}, 400)
        except Exception as e:
            sys.stderr.write(f'{type(e).__name__}: {e}\n')
            self.reply({'trouble': f'Something went wrong with this score ({type(e).__name__}).'}, 500)

    def reply(self, x, code=200):
        data = json.dumps(x, ensure_ascii=False, separators=(',', ':')).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8'); self.send_header('Content-Length', str(len(data)))
        self.end_headers(); self.wfile.write(data)


def main():
    folder = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else None
    kept = os.environ.pop('SCOREVIEWER_PORT', None)      # the port, open, from before an update
    server = Server(('127.0.0.1', PORT), Handler, not kept)
    if kept: server.socket.close(); server.socket = socket.socket(fileno=int(kept))
    try:
        with tempfile.TemporaryDirectory() as tmp:
            Handler.kit = MusicKit(folder, tmp)
            print(f'Score Viewer is at http://localhost:{PORT}/ (Control-C stops it)', flush=True)
            import signal
            signal.signal(signal.SIGTERM, lambda *a: threading.Thread(target=server.shutdown).start())
            try: server.serve_forever()
            except KeyboardInterrupt: pass
    except Updated:
        os.set_inheritable(server.fileno(), True)
        os.execve(sys.executable, [sys.executable, os.path.abspath(__file__), *sys.argv[1:]], {**os.environ, 'SCOREVIEWER_PORT': str(server.fileno())})


if __name__ == '__main__':
    main()
