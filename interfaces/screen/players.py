"""Virtual players: looks shown beside the avatar, each on a body and a stream of its own.

    players = Players(most=4)
    row = players.open("vita/nori_demo", size=256)     # {id, look, size, fps, viewer, status, offers}
    row = players.open("asset:assets/math/rainbow.py") # one asset file, the same way
    players.control(row["id"], "emotion", "joy")
    players.close(row["id"])

A player shares nothing with the app's avatar (the body the agent speaks through, and the hardware reads): opening,
driving or closing one cannot change what the avatar shows. Each live look is a hidden browser on the GPU, which
is why there is a limit.
"""
import itertools
import threading

from modules import jaeger_animation as face

SIZES = range(32, 1025)
ASSET = "asset:"


class PlayerError(ValueError):
    """A request that cannot be met; `code` is the HTTP status that says so."""
    def __init__(self, text, code=400):
        super().__init__(text)
        self.code = code


class Players:
    def __init__(self, most=4, popout=None):
        """popout: (address, title) -> None, opening a native window; None when the app has no windows of its own."""
        self.most, self._popout = most, popout
        self._bodies, self._lock, self._ids = {}, threading.Lock(), itertools.count(1)

    def open(self, look, size=256, fps=30, params=None, adapter=None):
        """params, adapter: for an asset whose file name is not enough (one cell of a sprite sheet: adapter "sprite",
        params {"cell": 3, "grid": [4, 2]})."""
        if not isinstance(look, str) or not isinstance(size, int) or size not in SIZES or not isinstance(fps, int) or not 1 <= fps <= 60:
            raise PlayerError("A player needs a look, a size from 32 to 1024 and a frame rate from 1 to 60")
        with self._lock:
            if len(self._bodies) >= self.most:
                raise PlayerError(f"{self.most} players are open, which is the most at once. Close one first.", 409)
            try:   # "asset:<path in this project>" plays one file; anything else is a look of a pack
                if (params is not None and not isinstance(params, dict)) or (adapter is not None and not isinstance(adapter, str)):
                    raise ValueError("params is a table of values and adapter a name")
                body = (face.open_asset_body(look[len(ASSET):], width=size, height=size, fps=fps, params=params, adapter=adapter) if look.startswith(ASSET)
                        else face.open_pack_body(look, width=size, height=size, fps=fps))
            except (ValueError, OSError) as exc:
                raise PlayerError(str(exc)) from exc
            body.start()
            key = f"p{next(self._ids)}"
            self._bodies[key] = (look, body)
        return self._row(key)

    def _row(self, key):
        look, body = self._body(key)
        return {"id": key, "look": look, "size": body.channel.width, "fps": body.channel.fps, "viewer": body.viewer,
                "status": body.status, "offers": body.manifest["capabilities"]}   # as known now: the page fills them in when it has loaded

    def _body(self, key):
        try:
            return self._bodies[key]
        except KeyError:
            raise PlayerError(f"No player {key}", 404) from None

    def list(self):
        return [self._row(key) for key in list(self._bodies)]

    def control(self, key, op, value=None):
        return self._body(key)[1].control(op, value, 30000)

    def popout(self, key):
        """The player in a window of its own. False when the app cannot open one: the page then opens a browser window."""
        look, body = self._body(key)
        if self._popout is None:
            return False
        self._popout(body.viewer, f"{look} · {body.channel.width} × {body.channel.height}")
        return True

    def close(self, key):
        with self._lock:
            _look, body = self._body(key)
            del self._bodies[key]
        body.close()

    def close_all(self):
        for key in list(self._bodies):
            self.close(key)
