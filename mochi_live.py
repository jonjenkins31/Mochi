#!/usr/bin/env python3
"""Mochi, live: the avatar's face, Jaeger Agent as its mind, this Mac's speaker and microphone.

    venv/bin/python mochi_live.py

One command: Mochi opens in its own window (the face on the stage, a chat beside it), the agent loads (about 20 s),
and then you talk to Mochi, type in the window, or type here.
    /scene <steps>   perform a scene (say, wait, emotion, action, look, hold, on, listen: see the Scene box in Jaeger Avatar)
    /scene <file>    the same, from a file
    /stop            stop what Mochi is saying, or a scene that is waiting for your line
    /quit

Mochi is a body: Jaeger Agent, plus this Mac's speaker, microphone and a browser tab as the display. Nothing of the
agent, the voice, the hearing or the face is written here. The agent (jaeger_agent.body) opens its voice, its hearing
and its body from the Jaeger modules in this venv; the body is the animation module playing the pinned avatar bundle
(avatar.lock.json, built by Jaeger Avatar). JP01 gives its own panel, speaker and microphone the same way.

Turn-taking is Jaeger Agent's: --duplex half (the default: the mic shuts while Mochi speaks) or --duplex quasi (the
agent's own echo-cancelling microphone and speaker, so you can talk over her).

For a run with nobody at the keyboard:  --script FILE (lines: "say: words", "scene: steps or a .scene file",
"hear: a WAV said into the mic", "sleep: seconds"; scenes/visitor.scene is an example scene for two),
--mic-file WAV (played into the microphone instead of the real one), --mute, --no-mic, --no-window, --events FILE.
--browser opens the same window's page in a browser tab instead.
"""
import json
import os
import sys
import threading
import time
import webbrowser
from pathlib import Path

from live import arguments, microphone
from live.arguments import FACES

ROOT = Path(__file__).resolve().parent
OMNI_V2_PYTHON = Path.home() / 'GITHUB/jaeger-module-omni/.venv/bin/python'


def main():
    args = arguments.parse(__doc__)

    if args.tools == 'full': os.environ['JAEGER_FULL_TOOLS'] = '1'   # the agent's worker inherits this: every tool, not the short list
    else: os.environ.pop('JAEGER_FULL_TOOLS', None)
    from jaeger_agent.body import AgentHost, Device
    from jaeger_animation.avatar import Speaker              # this Mac's speaker; a robot gives its own
    from interfaces.screen import DeviceWorker
    from interfaces.screen.serve import Screen

    class _OmniAgentHost(AgentHost):
        def command(self, first):
            return [str(self.python), '-u', '-m', args.worker]

    worker_py = os.environ.get('JAEGER_AGENT_PYTHON', '').strip()
    if not worker_py:
        worker_py = str(OMNI_V2_PYTHON) if (args.worker.startswith('jaeger_omni_v2') and OMNI_V2_PYTHON.is_file()) else sys.executable

    began, log_lock = time.monotonic(), threading.Lock()
    log = args.events.open('w') if args.events else None

    def record(entry):
        if log:
            with log_lock: log.write(json.dumps({'at': round(time.monotonic() - began, 3), **entry}, default=str) + '\n'); log.flush()

    screen_worker = None                    # Mochi's window: the Device's events reach its chat

    def on_event(e):
        if screen_worker: screen_worker.tell(e)
        if e.get('event') == 'audio': e = {**{k: v for k, v in e.items() if k != 'pcm'}, 'seconds': round(len(e['pcm']) * 3 / 8 / e['rate'], 2)}
        record(e)

    def show(line):
        record({'event': 'shown', 'text': line}); print(line, flush=True)

    from core import avatar_choice, settings as app_settings
    from interfaces.screen.players import Players
    config = app_settings.load()             # avatar.toml, with what the Settings page changed laid over it
    avatar = None if args.bundle else (args.avatar or config.get('player', {}).get('avatar') or None)
    lock = json.loads((ROOT / 'avatar.lock.json').read_text())   # the bundle this app pins; the engine checks it file by file
    try:   # a pack look: the engine opens it from avatars/ into one stream; who she is comes from her pack
        wear = ({'bundle': avatar_choice.body_request(avatar, config.get('stream', {})), 'who': avatar_choice.who(avatar)} if avatar
                else {'bundle': ROOT / lock['directory'], 'checksum': lock['checksums_sha256']})
    except ValueError as exc:
        if args.avatar: raise SystemExit(str(exc))            # asked for on the command line: say so and stop
        print(f"The saved avatar cannot be worn ({exc}). Wearing the pinned bundle instead.", flush=True)   # a bad saved setting must not stop the app starting
        avatar, wear = None, {'bundle': ROOT / lock['directory'], 'checksum': lock['checksums_sha256']}
    host = _OmniAgentHost(python=worker_py, log=ROOT / '.mochi/live-agent.log', cwd=ROOT)
    try:
        # quasi: the agent plays and hears through its own echo-cancelling device, so Mochi's speaker and mic stay out of it
        quasi = args.duplex == 'quasi'
        device = Device(host, wear.pop('bundle'), **wear,
                        speaker=None if args.mute or quasi else Speaker(),
                        session='mochi-live', workspace=ROOT / '.mochi/live-agent', show=show, on_event=on_event,
                        **({'audio_mode': 'quasi', 'mute': args.mute} if quasi else {}))
    except ValueError as exc: raise SystemExit(str(exc))
    if device.body is None: raise SystemExit('Nothing fills the animation slot in this venv: install jaeger-animation with the avatar engine.')
    manifest, controller = device.body.manifest, device.body.controller
    if avatar: url = device.body.viewer      # the stage reads the avatar's stream, as a hardware display does
    else:
        url = device.body.serve()
        if args.face: url = url.split('&face=')[0] + (f'&face={FACES[args.face]}' if FACES[args.face] else '')
    windowed = not (args.no_window or args.browser or args.script)

    def popout(address, title):             # a virtual player in a window of its own, beside Mochi's
        import webview
        webview.create_window(title, address, width=560, height=600, background_color='#000000')
    players = Players(most=int(config.get('players', {}).get('most', 4)), popout=popout if windowed else None)
    screen_worker = DeviceWorker(device)
    screen = Screen(screen_worker, {'name': manifest['name'], 'stage': url, 'voice': False, 'look': avatar or 'the pinned bundle',   # the face plays her voice
                                    'suggestions': [f"Hi {manifest['name']}!", 'Tell me a joke', 'How are you feeling?']}, players=players, avatar=device.body, settings=config, device=device).start()
    print(f"{manifest['name']} {manifest['version']}: face at {url}, window page at {screen.url}", flush=True)
    if screen.hardware.available: print(f"Hardware panel stream (for jaeger_hardware.display.drive): {screen.url}hardware/stream", flush=True)
    again = threading.Event()               # set by the page (POST /app/restart): close, then start again with the saved settings
    def restart():
        again.set()
        if windowed:
            import webview
            for window in list(webview.windows): window.destroy()   # open_window returns, and the app starts again below
    if windowed: screen.restart = restart
    if args.browser: webbrowser.open(screen.url)
    device.start()
    print('Loading the agent (its model, voice and hearing)…', flush=True)
    while not device.ready:
        if host.process is None or host.process.poll() is not None:
            raise SystemExit(host.why or f"The agent did not start. See {ROOT / '.mochi/live-agent.log'}")
        time.sleep(0.2)
    report = host.report or {}
    print('Ready. ' + ' · '.join(f"{part}: {' '.join(str(v) for v in report[part].values())}" for part in ('agent', 'voice', 'hearing') if isinstance(report.get(part), dict)), flush=True)
    record({'event': 'ready', 'report': report, 'face': url})

    if log:                                 # the face as it changes, so a run can be checked afterwards
        def watch(last=None):
            while True:
                s = controller.snapshot(); now = {k: s[k] for k in ('emotion', 'reaction', 'gaze', 'speaking')} | {'jaw': round(s['jaw'], 2)}
                if now != last: record({'event': 'face', **now}); last = now
                time.sleep(0.04)
        threading.Thread(target=watch, daemon=True).start()

    stream = microphone.listen(device, args.mic_file, quasi=quasi, off=args.no_mic)

    def step(line):
        """One typed line. False ends the session."""
        line = line.strip()
        if line in ('/quit', '/exit'): return False
        if line == '/stop': device.stop()
        elif line.startswith('/scene'):
            what = line[len('/scene'):].strip()
            device.scene(Path(what).read_text() if what and '|' not in what and len(what) < 250 and Path(what).is_file() else what)   # a file's name, or the steps themselves
        elif line: device.text(line)
        return True

    try:
        if args.script:
            device.run(args.script.read_text().splitlines())   # each step once the turn before it has ended and been played
            time.sleep(0.5)
        elif windowed:                      # the window owns the main thread; typing here still works beside it
            from interfaces.screen.window import open_window
            def typed():
                for line in sys.stdin:
                    if not step(line): break
            threading.Thread(target=typed, daemon=True).start()
            print('Mochi is open in its window. Close it to quit (or type here: /scene, /stop, /quit).', flush=True)
            open_window(screen.url, manifest['name'])
        else:
            print('Type to Mochi (/scene, /stop, /quit):', flush=True)
            for line in sys.stdin:
                if not step(line): break
    except KeyboardInterrupt:
        pass
    finally:
        try:
            if stream: stream.stop(); stream.close()
        finally:
            try: device.close()
            finally:
                screen.stop()                # the players and their hidden browsers close here, whatever went wrong above
                if log: log.close()
    if again.is_set(): os.execv(sys.executable, [sys.executable, *arguments.restart_arguments(sys.argv)])


if __name__ == '__main__':
    main()
