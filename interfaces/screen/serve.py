"""Mochi's window server: the screen (built from web/), its config, and the agent's routes.

Copied from Jaeger Agent Omni's UI (jaeger-module-omni, jaeger_omni_v2/ui/serve.py) on November 24, 2026, and Mochi's
own from here. The worker is Mochi's Device behind interfaces.screen.DeviceWorker.

    screen = Screen(DeviceWorker(device), {'name': 'Mochi', 'stage': face_url, 'voice': False}).start()

Routes the screen uses, the same ones Jaeger Avatar's server answers, so an app that copies this UI keeps them:
GET /ui/config, GET /health, GET /agent/events (a stream), POST /agent/text, POST /agent/interrupt.
"""
import json
import queue
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

SCREEN = Path(__file__).with_name('screen')   # the built screen: cd web && npm run build
KEEP = 15   # seconds between keep-alives on the event stream


class Screen:
    def __init__(self, worker, config=None, port=0):
        """worker: a DeviceWorker. config: name, title, stage (a page for the stage pane, or None), tabs
        ([{name, url}] added to the side panel), suggestions (starter prompts)."""
        self.worker = worker
        cfg = {'name': 'Agent', 'stage': None, 'tabs': [], 'suggestions': [], **(config or {})}
        cfg.setdefault('title', cfg['name'])
        self.config = cfg
        self.http = ThreadingHTTPServer(('127.0.0.1', port), self._handler())
        self.http.daemon_threads = True

    @property
    def url(self):
        return f'http://127.0.0.1:{self.http.server_port}/'

    def start(self):
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        return self

    def stop(self):
        self.http.shutdown(); self.http.server_close()

    def health(self):
        w, r = self.worker, self.worker.report or {}
        part = lambda k: (r.get(k) or {}).get('model')
        return {'ready': bool(w.ready), 'brain': f"Mochi's agent · {part('agent')}" if w.ready else 'Loading…',
                'voice': part('voice'), 'hearing': part('hearing'), 'why': w.why}

    def _handler(self):
        screen = self

        class Handler(SimpleHTTPRequestHandler):
            def __init__(self, *a, **k): super().__init__(*a, directory=str(SCREEN), **k)
            def log_message(self, *a): pass

            def _json(self, data, code=200):
                body = json.dumps(data).encode()
                self.send_response(code); self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)

            def do_GET(self):
                path = urlparse(self.path).path
                if path == '/ui/config': return self._json(screen.config)
                if path == '/health': return self._json(screen.health())
                if path == '/agent/events': return self._events()
                super().do_GET()

            def _events(self):
                q = screen.worker.listen()
                self.send_response(200); self.send_header('Content-Type', 'text/event-stream')
                self.send_header('Cache-Control', 'no-store'); self.end_headers()
                try:
                    while True:
                        try: e = q.get(timeout=KEEP)
                        except queue.Empty: self.wfile.write(b': keep\n\n'); self.wfile.flush(); continue
                        if e is None: break   # the worker stopped
                        self.wfile.write(b'data: ' + json.dumps(e).encode() + b'\n\n'); self.wfile.flush()
                except OSError:   # the page went away
                    pass
                finally:
                    screen.worker.unlisten(q)
                self.close_connection = True

            def do_POST(self):
                path = urlparse(self.path).path
                try: body = json.loads(self.rfile.read(int(self.headers.get('Content-Length') or 0)) or b'{}')
                except ValueError: return self._json({'error': 'Not JSON'}, 400)
                try:
                    if path == '/agent/text': screen.worker.send({'op': 'text', 'text': str(body.get('text', ''))[:4000]})
                    elif path == '/agent/interrupt': screen.worker.send({'op': 'interrupt'})
                    else: return self._json({'error': 'No such route'}, 404)
                except RuntimeError as e:
                    return self._json({'error': str(e)}, 503)
                self._json({})

        return Handler
