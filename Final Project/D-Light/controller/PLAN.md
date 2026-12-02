# Plan: jarvis as a care controller for the sunflower

Status: steps 2–7 built and tested on December 2, 2026 (see the Steps table); step 1 waits for someone to move the joystick, steps 8–9 for the sunflower Pi. Sections marked **⏸ BLOCKED** need the sunflower Pi, which is not available yet; they are left open on purpose and will be filled in when it is.

## Goal

A second Raspberry Pi, **jarvis**, becomes a hand-held "care station" for the sunflower. With a joystick and a small screen the user can:

| Action | Input on jarvis | What it means |
| --- | --- | --- |
| **Water** | Rotate the joystick to choose how much water, press to pour | The right amount makes the flower happy; too little leaves it thirsty, too much drowns it |
| **Change soil** | Choose it in the menu, press | Fresh soil; needed every few days, wasted if done too often |
| **Pet** | Choose it in the menu, press (or wiggle the stick) | The flower reacts by mood: delighted, shy, or still sulking |

The physical sunflower reacts to each action, and the web flower shows the care state (moisture, soil, last actions) next to the sunlight it already shows.

## Hardware (checked on jarvis, December 2, 2026)

| Part | Where | Status |
| --- | --- | --- |
| SparkFun Qwiic Joystick | Mini PiTFT's STEMMA QT port, I2C `0x20` | ✅ detected, firmware v2.6, reads x≈510 y≈514 at rest, button 1 = released. Full range not yet logged on jarvis. |
| Adafruit Mini PiTFT 135×240 + 2 buttons (GPIO 23/24) | on the header | ✅ works; stop `piscreen.service` before using it |
| Rotary encoder | | ❌ board faulty (powered, never answers on I2C); not used |

Optional later, no extra wiring changes needed: the MPR121 touch pads and the USB speaker for sound effects.

## How it fits the existing system

```
jarvis (controller)                                  sunflower Pi
┌───────────────────────────┐   HTTP over the LAN    ┌──────────────────────────────────────────────┐
│ controller/jarvis_care.py │ ─ POST /api/care ────► │ web/app.py :8000                              │
│  joystick + Mini PiTFT    │ ◄─ outcome + state ─── │   care.py decides the outcome, stores it      │
└───────────────────────────┘                        │   ├─► POST :8766/demo {"cmd": "care ..."}     │
                                                     │   │     flower_plus.py acts it out (servos,   │
                                                     │   │     OLED face, voice)                     │
                                                     │   └─► /api/state + events ─► browser          │
                                                     └──────────────────────────────────────────────┘
```

Why this way:

- **The web app is the single source of truth.** It already runs on the sunflower Pi, already owns promises and events, and already forwards commands to the flower (`/api/demo/flower` → port 8766). Care becomes one more thing it owns, so the page, the physical flower and jarvis always agree.
- **jarvis only talks to port 8000.** Port 8766 (`flower_demo.py`) listens on the sunflower Pi's localhost only, and that should stay that way.
- **The outcome is decided once, on the server**, by a pure function like `pet.compute_state()`, so it can be unit tested and every display shows the same result.
- **New logic goes into new files** (`care.py`, `controller/`). The mirrored teammate files (`app.py`, `pet.py`, `store.py`, `index.html`, `flower_plus.py`) get only small hooks, so the next sync from ht534 merges easily. The changes should be offered back upstream.

## The care rules (`web/care.py`, new)

Numbers are first guesses to tune after trying it.

**Soil moisture**, 0–100 %:
- The pot holds **400 ml** at 100 %. So 1 ml = 0.25 %.
- It dries by **3 % an hour** (about 70 % a day), so the flower needs water roughly once a day.
- New state starts at 50 %.

**Pouring**, judged on the moisture *after* the pour:

| Moisture after pouring | Outcome | Flower |
| --- | --- | --- |
| below 55 % | `too_little` | "Still thirsty..." Small perk-up only |
| **55–85 %** | **`just_right`** | Happy: lifts its head, sways, "Ahh, perfect!" |
| 85–100 % | `too_much` | Worried: "Whoa, that's a lot of water!" |
| over 100 % | `drowning` | Droops, shakes: "Glub glub... I'm drowning!" Excess spills; soil gets waterlogged |

So the right amount depends on how dry the soil is now: a dry pot (20 %) needs 140–260 ml; a moist one (60 %) needs at most 100 ml. The user has to look at the flower's state, not always pour the same.

**Waterlogged:** after `drowning`, the flower stays "soggy" for 6 hours and loses some soil quality. Two drownings in a day: the soil goes "sour".

**Soil quality**, 0–100 %:
- New soil is 100 %. It loses **10 % a day**, and 15 % more each time the pot drowns.
- Below 40 % the flower is "tired soil". Changing the soil resets it to 100 % and moisture to 50 %.
- Changing soil when quality is still above 80 % counts as `wasted`: "But I just got new soil!"

**Petting**, by mood:

| Mood | Response |
| --- | --- |
| happy / thriving | Delighted wiggle, `happy` face |
| thirsty, soggy, tired soil | Leans in, then hints at what's wrong ("I'm a bit thirsty...") |
| sulking (3 dark days, existing rule) | Turns away: "Hmph. Water won't fix this, I need sun." |
| petted more than 5 times in 2 minutes | "Okay, okay, that's enough!" |

**Link to the existing game:**
- Care does **not** replace sunlight: watering never pays off sunlight debt or ends sulking. Only sun does.
- `health` gets one extra input: if the flower is drowning, bone dry (< 15 %) or has sour soil, health drops one step.
- New achievements: **Green Thumb** (5 `just_right` waterings), **Fresh Start** (change soil when it's tired), **Gentle Hands** (pet it on 3 different days).
- `message_for()` gets care lines, below the UV and sulking lines in priority.

`care.py` is pure functions: `apply(record, action, now, ml, mood)` → (new record, outcome, line), and `view(record, now)` for display. The record (in `web_state.json`, key `care`) keeps moisture and soil with the time they were set; they are aged lazily from that time, so nothing has to tick in the background and a restart loses nothing.

## The controller on jarvis (`controller/jarvis_care.py`, new)

**Screen flow** (135×240, upright):

```
 HOME            WATER                    RESULT
┌──────────┐    ┌──────────┐             ┌──────────┐
│ D-Light  │    │  Water   │             │ ✓ PERFECT│
│ 💧 42%   │    │ 💧 42%   │  press      │ 💧 71%   │
│ 🌱 good  │ ►  │ ▓▓▓░░░░  │ ─────────►  │ "Ahh,    │
│ ☀ happy  │    │  120 ml  │  (pour)     │ perfect!"│
│ >Water   │    │  ↻ more  │             │          │
│  Soil    │    │  ↺ less  │             │ press=ok │
│  Pet     │    │ press=pour│            └──────────┘
└──────────┘    └──────────┘
```

- **Home**: moisture, soil, mood (from `GET /api/state`, every 3 s). Stick up/down moves the cursor, press opens the action.
- **Water**: **rotating the stick clockwise adds water, anticlockwise takes it away**; one full circle = **50 ml**, range 0–400 ml. A bar shows the amount and how full the pot would be; the 55–85 % band is marked on the bar, so a careful user can aim. Press pours. The Mini PiTFT's top button cancels.
- **Soil / Pet**: a confirmation screen, press to do it.
- **Result**: the outcome and the flower's line, for 5 s or until a press.
- Offline (sunflower Pi not reachable): the screen says so and actions are disabled, never queued.

**Reading rotation:** the joystick has no rotation axis, so "rotate" means **moving the stick in a circle**. Each reading gives an angle `atan2(y − cy, x − cx)` when the stick is pushed out past a dead zone (radius > 200 of 512). The change in angle between readings, unwrapped to −180..180°, is added up; 360° = 50 ml. Readings inside the dead zone are ignored, so letting go doesn't change the amount. Read at 50 Hz with raw registers (`0x03`, 10-bit X/Y + button), no extra library. Lab 4's sugar dispenser already counted joystick circles the same way; reuse its approach and its axis-sign options (`--x-sign`, `--y-sign`).

**Code layout** (testable on the Mac without hardware):

| File | What |
| --- | --- |
| `controller/joystick.py` | Raw register reads; `Rotation` class that turns (x, y) samples into ml. A fake joystick for tests. |
| `controller/screen.py` | Draws the screens with PIL; the Mini PiTFT backend on jarvis, a PNG backend on the Mac |
| `controller/client.py` | `GET /api/state`, `POST /api/care`; timeouts and the offline state |
| `controller/jarvis_care.py` | The state machine (home → action → result) and the main loop |
| `controller/test_controller.py` | Rotation maths, the state machine with a fake joystick, screen and server |

Run on jarvis with `~/venv/bin/python`, as a systemd unit like the earlier labs, with `piscreen.service` stopped while it runs. Sunflower address from `DLIGHT_WEB_URL`.

## Web changes

**API (`web/app.py`, a small hook):**

| Method | Path | Body | Reply |
| --- | --- | --- | --- |
| POST | `/api/care` | `{"action": "water", "ml": 120}`, `{"action": "soil"}`, `{"action": "pet"}`, plus `"source": "jarvis"` | `{"ok", "outcome", "line", "care": {moisture, soil, flags}}` |

It validates the body (ml 0–400, known action), stores a `care` event, computes the outcome with `care.py`, forwards it to the flower (below), and returns. `/api/state` gains a `care` block, and the events list gains `care` events.

**Page (`web/static/index.html`):**
- A **Care** panel: moisture gauge with the 55–85 % band marked, soil quality, a "soggy" or "tired soil" warning, the last 5 care actions with their outcome and source (jarvis / page).
- Pixel-flower animations on `care` events: water drops (and a puddle when drowning), a soil swap, hearts for petting.
- The same three actions as buttons in the demo controls, so it can be shown without jarvis.
- Use the Impeccable skill for this UI work, per the project rules.

## The flower's reactions

**Code that can be written now** (the API is visible in `flower_plus.py` and `flower_demo.py`: `head.move(pan, lift, duration, ease)`, `face.show(name)`, `say_line()`, `voice.say()`, `motions.nod()`):
- `flower_plus.py` gains commands `care water <outcome> <ml>`, `care soil <outcome>`, `care pet <outcome>`, added to `DEMO_CMDS` the same way `talk` was, so `/api/demo`-style forwarding works.
- One `act_*` method per outcome, in the style of `act_sulk` / `act_eat`:
  - `just_right`: lift to 1.0, gentle sway, `happy`, "Ahh, perfect!"
  - `too_little`: small lift, `neutral`, "Still thirsty..."
  - `too_much`: shake (pan ±15°), `worried`
  - `drowning`: droop to lift 0.2, shake, a new `soggy` face, "Glub glub..."
  - soil `fresh` / `wasted`; pet `delighted` / `hint` / `refused` / `enough`
- New OLED faces (`soggy`, maybe `content`) drawn the same way as `sulky` in `extra_faces()`.
- If the flower is not reachable, `/api/care` still records the action and the page still shows it; the reply says the flower did not move.

**⏸ BLOCKED, fill in when the sunflower Pi is available:**
- [ ] Check the `sunflower` package (Yuge-225/D-Light) for the real limits: pan and lift ranges, servo speeds, which `motions` exist beyond `nod`, and which face names the OLED really has.
- [ ] Try each reaction on the real servos with a hand near the flower. Tune timings.
- [ ] Look at the new faces on the real 128×32 OLED.
- [ ] Decide whether a care reaction can interrupt another one (a dock reaction, a conversation) or waits. Check how the program's event queue orders commands.
- [ ] Sound: whether the flower's speaker plays a pouring or splashing sound effect, and how the voice handles overlap (see `wait_voice()`).

## Network

**⏸ BLOCKED, fill in when the sunflower Pi is available:**
- [ ] Sunflower Pi hostname and address; whether it joins the same Tailscale tailnet as jarvis (simplest: `tailscale up` there too) or both use the same hotspot for the show.
- [ ] Confirm port 8000 is reachable from jarvis (`curl http://<sunflower>:8000/api/state`).
- [ ] Where the web app and `flower_plus.py` actually live on that Pi (`~/dlight_web`, `~/dlight_badge`, `~/IDD_Final_Project`) and how `start_all.sh` is launched there.

Development until then: run `web/app.py` on the Mac or on jarvis with a demo data folder (`DLIGHT_SUNFLOWER_DATA=.../demo_data`); its forward to port 8766 fails gracefully, so the whole controller → web path can be built and tested without the sunflower.

## Steps

| # | Step | Where | Needs the sunflower Pi? |
| --- | --- | --- | --- |
| 1 | Log the joystick's full range and its circle direction on jarvis (`jarvis_care.py --calibrate`) | jarvis | no — **to do: needs a hand on the stick** |
| 2 | ✅ `care.py` rules + unit tests (`web/test_care.py`) | Mac | no |
| 3 | ✅ `/api/care`, `/api/care/reset`, `care` in `/api/state`, `care` events, store hook; care lines in `talk.py` | Mac | no |
| 4 | ✅ Controller: `joystick.py`, `flow.py`, `screen.py`, `client.py`, `jarvis_care.py`; `test_controller.py` | Mac | no |
| 5 | ✅ Runs on jarvis (systemd unit `dlight-care`, real joystick and Mini PiTFT) against the web app on the Mac over Tailscale. Pouring by hand not yet tried. | jarvis | no |
| 6 | ✅ Web "Water & soil" card, pour/soil/pet buttons, action log, pixel-flower drops, soil specks and puddle; three achievements | Mac | no |
| 7 | ✅ `flower_plus.py`: `care <action> <outcome>` commands, one reaction per outcome, `soggy` OLED face; tested against a stand-in sunflower (`web/test_flower_care.py`), including servo speeds | Mac | the real check is step 8 |
| 8 | ⏸ Real reactions on the servos and OLED, tuning | sunflower Pi | **yes** |
| 9 | ⏸ Network between jarvis and the sunflower Pi; end-to-end test | both | **yes** |
| 10 | README section, demo script, offer the hooks back to ht534 | Mac | no |

## Testing

- Unit tests for `care.py` (each outcome at its edges, drying over time, soggy and sour soil, `wasted` soil change, pet limits) and for the joystick rotation (clockwise and anticlockwise, dead zone, wrapping past ±180°).
- The controller state machine with a fake joystick and a fake server.
- On jarvis: rotate a full circle each way and check 50 ml per turn; pour each outcome against a local web app; pull the network and check the offline screen.
- ⏸ End to end with the real flower (steps 8–9).

No step costs money: no paid APIs, no cloud. Talking (Groq) is not touched by this feature.

## Open questions

- Should the screen show the exact moisture and the 55–85 % band (easier, more of a tool), or only words like "dry / moist / soaked" (harder, more of a game)? The plan shows both; pick one after a user test.
- Should water also make the flower *grow*, or keep growth tied to sunlight only? The plan keeps it sunlight only, to keep the project's point.
