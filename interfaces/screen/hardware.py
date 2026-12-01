"""The hardware output: the avatar's stream, converted for the panel, as a stream of its own.

    hardware = Hardware(lambda: avatar_body.channel, lambda: Calibration(**settings["panel"]))
    for wire in hardware.read(): ...     # wire frames (8-byte header, then the panel's bytes), as the engine's streams are

A display driver reads this (GET /hardware/stream) and lights its panel; the Outputs page shows the same bytes. It
reads the avatar only: virtual players are other bodies and never arrive here. The calibration is read again for
every frame, so a change on the Settings page shows at once.
"""
from jaeger_animation.avatar.stream import frame, parse

from hardware.panel import convert


class Hardware:
    def __init__(self, channel, calibration):
        """channel: () -> the avatar's Channel, or None when the avatar has no stream. calibration: () -> Calibration."""
        self._channel, self._calibration = channel, calibration

    @property
    def available(self):
        return self._channel() is not None

    def read(self):
        channel = self._channel()
        if channel is None:
            return
        for wire in channel.read():
            width, height, number = parse(wire)
            cal = self._calibration()
            if not width:
                yield wire                                  # no picture yet
                continue
            yield frame(cal.width, cal.height, number, convert(wire[8:], (width, height), cal))
