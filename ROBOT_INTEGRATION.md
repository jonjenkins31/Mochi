# Robot integration: how a robot joins the Jaeger stack

Mochi is the virtual robot: it is set up the way a physical Jaeger robot is set up, with virtual hardware. Its
`robot/` folder is the part every robot has and every robot writes for itself: **what the robot can do, the gate in front of
it, and the driver that does it.** To put Jaeger Agent on a real robot, keep this layout and replace one file
(the driver) and one table (the capabilities).

## The layers

```
 person ── voice / chat ──► Jaeger Agent (the mind)               jaeger-module-agent
                               │  hears (stt slot), speaks (tts slot), reasons, calls tools
                               │  its tools include the robot's: mochi_look_at, mochi_show, ...
                               ▼
                    capability server (robot/)                     robot/server.py  (MCP over HTTP, 127.0.0.1:8797)
                               │  one tool per capability in capabilities.yaml
                               ▼
                    the gate                                       robot/core.py
                               │  capability exists → mode allows it → emergency stop (motion) → parameter limits
                               │  every decision written to the black box (.mochi/robot/log.jsonl)
                               ▼
                    the driver                                     robot/virtual.py   ← a physical robot replaces this
                               │  run(target, op, args) · stop() · status()
                               ▼
     Mochi: the app's avatar (face, gaze) and a display player     JP01: its bus → Jetson → controllers → firmware
```

The agent never talks to hardware. It calls a capability; the robot decides whether that capability may run now,
and how.

## What each piece is, in Mochi

| Piece | File | What it holds | On a physical robot |
| --- | --- | --- | --- |
| Capabilities | `robot/capabilities.yaml` | Each ability: summary, modes, safety class, parameters and limits, dispatch target | Same shape (JP01: `hardware/packages/jp01/capabilities.yaml`); its own abilities and limits |
| Gate | `robot/core.py` | Mode, then emergency stop, then limits; refusals say why; black-box log | Same code. The mode and stop come from the robot's supervisor instead of a file |
| Driver | `robot/virtual.py` | The app's avatar (`/api/avatar/act`) and a display player (`/players`) | A module with the same three functions that publishes to the robot's bus (JP01: `CapabilityRequest` on `/act/capability`) |
| Capability server | `robot/server.py` | The capabilities as MCP tools, served on this machine | Runs on the robot, next to its supervisor |
| Operator controls | `robot/__main__.py` | `mode`, `estop`, `release`, `status`, `call`, `connect` | The console's mode and e-stop buttons, a hardware e-stop |
| Connection | `connect` (run by `run.sh`) | Registers the server with the agent once, all capabilities granted; after that the operator owns the grants | Same |

Around `robot/`, Mochi is already the rest of a robot:

| Part | Where |
| --- | --- |
| Mind, voice and hearing | Jaeger Agent (`./run.sh` starts its desktop app as Mochi). Voice is open-mic half duplex with echo cancelling by default |
| Body: face and its streams | `jaeger-module-animation`, wearing a pack from `avatars/` (`avatar.toml`) |
| Panel output | `GET /hardware/stream` and `jaeger-module-hardware` (`[config.panel]` in `avatar.toml`) |
| The robot's own media | `assets/`, `scenes/` |
| State | `.mochi/agent` (the agent), `.mochi/robot` (mode, emergency stop, log) |

## One action, end to end

1. The person says "look to your left".
2. The agent hears it and calls `mochi_look_at(direction="left")`. The tool exists because the operator granted
   `look_at` to the agent. The connection's preset is `robot`, so each granted capability is the agent's own tool,
   with the server's schema; its choices are an enum the model can see.
3. The server runs the gate. In `bench` mode with the stop released and `left` among the declared choices, it
   passes, and the black box records it.
4. The driver turns `left` into a gaze of `[-1, 0]` and posts it to the app. The avatar looks left.
5. The result goes back to the agent, which answers the person.

If the stop is engaged, step 3 refuses with "The emergency stop is engaged (reason); an operator must release it".
The agent receives that and tells the person; it cannot release the stop.

## Safety: three layers, each independent

1. **The agent.** It can call only granted capabilities, and the operator grants and revokes them in the app's
   Connections. While the agent is paused or read-only, only read-only capabilities (`status`) run.
2. **The robot's gate.** Modes work as on JP01: `bench` (default), `teleop` and `maintenance`. Entering
   `maintenance` engages the stop, and leaving it does not release it. `safety: motion` capabilities are refused
   while the stop is engaged. Only the operator releases it, never the agent and never on a timer.
3. **The hardware.** Firmware limits, watchdogs and a physical e-stop. Mochi has none: it is virtual. A physical
   robot must, and must not rely on layers 1 or 2 for them.

`stop` is always allowed, in every mode and under the stop: it returns the robot to rest (eyes centred, display
cleared).

## Making a physical robot from this

1. **Start from Mochi's layout.** Your robot project has `robot/`, `avatars/`, `assets/`, `avatar.toml` and
   `run.sh`.
2. **Write `robot/capabilities.yaml`** from the robot's hardware package: one entry per ability the agent may ask for.
   Give the real limits (`min`, `max`, `choices`) and mark anything that moves `safety: motion`. Leave out what the
   agent should never do; the agent can do nothing that is not in this file.
3. **Write the driver**: `robot/<name>.py` with `run(target, op, args)`, `stop()` and `status()`, each returning a
   dict with `ok`. Name it in `capabilities.yaml` (`driver: <name>`). For JP01, `run` publishes
   `CapabilityRequest(name, args, source="agent")` on `/act/capability` and returns the `CapabilityResult` from
   `/sense/capability`. That keeps JP01's own capability node (mode, latch, device limits) in front of the
   motors as a second gate.
4. **Point the gate at the supervisor.** On a robot, `core.state()` reads the supervisor's mode and its
   `EStopLatch` (JaegerOS `jaeger_os/hardware/safety.py`) instead of `.mochi/robot/state.json`. The operator commands
   then become the console's buttons.
5. **Run the server on the robot.** Bind it where the agent can reach it. If that is another machine, put
   authentication in front of it (the connection supports a bearer token, `token_env`). Then connect the agent and
   review the grants.
6. **Verify on the robot**, not on a desk: every capability once in each mode; a refusal under the stop; `stop` from
   every state; what happens when the agent, the link and the UI drop (the robot must come to rest); and the black
   box against what physically happened.

## Moving Mochi onto a robot: the checklist

The order to take it in. Each step leaves something that runs before the next one starts.

1. **Copy the capabilities.** Read the robot's hardware package (JP01: `hardware/packages/jp01/capabilities.yaml`)
   and write the subset the agent may use into `robot/capabilities.yaml`, with that robot's limits. Set
   `driver: <name>` and its modes.
2. **Write the driver beside the virtual one** (`robot/<name>.py`). Start with `status()` alone, reading the robot's
   state, and check `venv/bin/python -m robot status` on the robot.
3. **Add `stop()`**, then one capability that does not move (an emotion on the face, a display). Try it with
   `venv/bin/python -m robot call ...` before the agent is connected.
4. **Point the gate at the supervisor** (`core.state()`), so the robot's mode and its e-stop latch are what the gate
   reads. Check a refusal under the physical e-stop.
5. **Add the motion capabilities, one at a time**, at reduced limits, each tried with `robot call` and then by the
   agent in chat. Raise the limits only after a run on the robot.
6. **Connect the agent** (`./run.sh`, or `venv/bin/python -m robot connect` against the agent's state folder), review
   the grants in Connections, and try every capability by voice.
7. **Drop tests**: stop the agent, the server and the network in turn while a capability runs, and check that the
   robot comes to rest and the black box says so.

Keep `driver: virtual` working beside the new driver: it is how the agent side is tested away from the robot.

## Commands

```bash
./run.sh                                          # the app and the capability server; connects them on first run
venv/bin/python -m robot status                   # mode, stop, capabilities and the modes they run in
venv/bin/python -m robot mode teleop              # bench | teleop | maintenance (maintenance engages the stop)
venv/bin/python -m robot estop "cable snag"       # engage the stop
venv/bin/python -m robot release                  # release it
venv/bin/python -m robot call look_at '{"direction": "up left"}'   # one capability, through the gate
tail -f .mochi/robot/log.jsonl                    # the black box
venv/bin/python -m pytest -q dev/tests/test_robot.py
```

## Verified, and not

Verified on December 10, 2026, on the running app:
- The agent, asked in chat to "look up and to the left", called `mochi_look_at`, and the avatar's eyes moved.
- Asked to "show the rainbow math animation on your display", it called `mochi_show` with
  `assets/math/rainbow.py`, and a display window opened.
- With the stop engaged, its `look_at` was refused and it told the person why.
- A capability call from the agent's tool takes 44 to 58 ms. The first after start-up took 9 s, because it
  attached the avatar while the app was still loading.
- Live checks:
  - `stop` centred the eyes and cleared the display.
  - Entering `maintenance` engaged the stop and refused `emote`, while `stop` still ran.
  - Returning to `bench` left the stop engaged until `release`.

The tests in `dev/tests/test_robot.py` cover:
- the gate's order and its refusals;
- dispatch to the driver;
- the MCP server over stdio and over HTTP, through Jaeger Agent's own connection code;
- connecting once, with the operator's grants kept.

Not verified:
- Voice requests to the robot. They take the same tool path as chat, but no spoken request has been tried yet.
- Any physical hardware. A JP01 driver is not written yet. The capability server has no authentication, so it
  listens on this machine only.
- `./run.sh --body` (the launcher with no screen) does not connect the robot. Only the desktop app does.
