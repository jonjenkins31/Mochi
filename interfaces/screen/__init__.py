"""Mochi's window: the chat and side panel copied from Jaeger Agent Omni's UI (now Mochi's own files), with Mochi's face
on the stage. mochi_live.py opens it. The screen's agent routes reach Mochi's Device through DeviceWorker."""
import queue
import threading


class DeviceWorker:
    """What the screen's server expects of an agent (send, listen, ready, report), answered by jaeger_agent.body.Device.
    Device events come in through tell(), which mochi_live.py calls from the Device's on_event."""
    def __init__(self, device):
        self.device, self.lock, self.listeners = device, threading.Lock(), set()

    @property
    def ready(self): return bool(self.device.ready)

    @property
    def report(self): return getattr(self.device.host, 'report', None) or {}

    @property
    def why(self): return getattr(self.device.host, 'why', '') or ''

    def send(self, data):
        if not self.ready: raise RuntimeError('The agent is still loading')
        if data.get('op') == 'text': self.device.text(data['text'])
        elif data.get('op') == 'interrupt': self.device.stop()

    def listen(self):
        q = queue.Queue()
        with self.lock: self.listeners.add(q)
        return q

    def unlisten(self, q):
        with self.lock: self.listeners.discard(q)

    def tell(self, event):
        """One Device event for every open screen; her sound stays out (Mochi's own speaker plays it)."""
        event = {k: v for k, v in event.items() if k != 'pcm'}
        with self.lock:
            for q in list(self.listeners): q.put(event)
