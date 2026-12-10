# Arm leaves: laser-cut parts and integration notes

The sunflower now has two arm leaves, each on its own servo. The code is on the team repository's branch [`day-flow-web-badge`](https://github.com/Yuge-225/D-Light/tree/day-flow-web-badge), commit `00543f2` (2026-12-02), not yet merged into `main`. This folder holds the laser-cut leaves that go on those servos. Written 2026-12-02. **Nothing here has been cut or fitted yet.**

![Left and right leaf with the horn pocket, and the horn-fit coupon](leaves_preview.png)

## What the teammates' code does (as read from the branch)

| Item | Value |
| --- | --- |
| Servos | Servo pHAT channel 2 = left leaf, channel 3 = right leaf, mirrored. Same PCA9685 and I2C bus as the head (ch 0 pan, ch 1 lift). |
| Code | `sunflower/hw/leaves.py`; called from `web/flower_plus.py` |
| Angles | `config.py`: `LEAF_LEFT_DEG = (64, 94, 128)`, `LEAF_RIGHT_DEG = (78, 58, 22)` (down, rest, up), calibrated 2026-12-02 with `tools/calibrate_leaves.py`. About 30° down and 35° up from rest. |
| When they move | Docking with the goal met: flap 3 times and stay up. Goal missed: a small lift, then sink for 2 s and stay down. New day: stretch, then rest. Morning plan: the right leaf waves. Sulking (three dark days): hang low. |
| Holding | `LEAF_RELEASE = True`: pulses stop once a leaf is still, so the servo does not buzz. The gears alone hold the leaf there. |
| Test by hand | `curl -X POST localhost:8766/demo -d '{"cmd":"leaves_happy"}'` (also `leaves_sad`, `leaves_rest`, `leaves_wake`, `leaves_wave`) |
| Power | Four servos share the pHAT's USB-C: 5 V / 3 A or more. |

The leaves follow the same goal as the badge's screen (`got >= goal`, minutes), so the badge and the flower agree on whether the day was good.

## The cut file

`leaves_cut.svg` holds one leaf for each side and a coupon, at true size. Sheet: 217 × 89 mm. Red hairline means cut, and blue hairline means score (the veins). These colours are the usual convention, but check your lab's own colour rules before sending the file. `leaves_preview.png` is the same drawing with labels. It is for reading only; do not cut it.

| Leaf | Value |
| --- | --- |
| Servo shaft to tip | 90 mm |
| Blade width | 44 mm |
| Stalk | 15 mm wide, 24 mm long. It carries the horn pocket. |
| Mass, 3 mm | about 4.7 g in plywood, 8.6 g in acrylic. The centre of mass is 46 mm from the shaft, so the load is about 0.04 kg·cm. An MG90S gives about 1.8 kg·cm. |

**How it holds the horn.** The servo's single-arm horn stays screwed to the servo. The leaf has a through-cut pocket shaped like the horn (round hub and tapered arm), so the leaf slides over the horn. The horn's arm turns the leaf by its shape, so there is no screw through the leaf and glue never takes the turning load. A few dots of glue only keep the leaf from sliding off the shaft. The horn's centre screw stays reachable through the round part of the pocket.

**Why two different parts.** The veins are scored on one face only. A single part flipped over would put one leaf's veins on the back, so the file has a mirrored pair. The tip curls upward on both, so they read as raised arms.

**Change a size.** Edit and re-run the script; it uses the standard library only.

```bash
python3 make_leaves.py --length 100
```

```bash
python3 make_leaves.py --clr 0.2
```

The horn's measurements are at the top of `make_leaves.py`. They are **assumed** from the double-arm horn the teammates measured (33 mm tip to tip, 8 mm at the centre, 2 mm thick; `cad/v1.py`). Measure the single-arm horn the leaf servos actually use, put the numbers in, and re-run.

## Before cutting

1. **Measure the horn**: hub diameter, centre to arm tip, arm width at the hub and at the tip.
2. **Cut the coupon first.** It is the strip with three pockets: one hole means 0.00 mm drawn clearance per side, two holes 0.10 mm, three holes 0.20 mm. The beam widens each pocket a little more. Choose the pocket the horn pushes into by hand without wobble, then re-run with that `--clr`.
3. **Material.** Use 3 mm plywood or basswood, painted green, or 3 mm green acrylic. Plywood weighs half as much and takes hot glue. Hot glue does not hold on smooth acrylic (it already let go on the printed stem), so use epoxy or CA on acrylic.

## Fitting

1. Stop the flower: `systemctl --user stop sunflower`.
2. Take the horn off and centre the servo on its rest angle. Put the horn back so its arm points the way the leaf should point at rest, roughly sideways and slightly up, then screw it down.
3. Push the leaf over the horn, veins facing out, and add the glue dots.
4. **Re-run `tools/calibrate_leaves.py`.** The angles in `config.py` were found with whatever was on the servos on 2026-12-02. A re-seated horn and a 90 mm leaf change where it touches the body.
5. Start the flower again and try `leaves_happy` and `leaves_sad`.

## Integration: what to check

The software side is already wired in on the teammates' branch. What is left is physical. These are things to check, not known problems:

1. **The proximity sensors.** The flower turns its head toward whatever its three VCNL4040 sensors see. If a moving leaf passes in front of a sensor, the flower may read the leaf as a person and turn toward its own arm. Run `leaves_happy` and watch whether the head reacts. If it does, shorten the leaf (`--length`) or narrow the swing during calibration.
2. **The badge on the dock.** The cradle puts the badge outside the pot rim, with its top about 55 mm above the rim. The cradle's position on the rim is not decided yet. A drooping 90 mm leaf must not land on the badge or the magnetic cable, so choose the cradle position with the leaves in their "sad" pose. The badge should not sit under either leaf.
3. **Holding pose.** The pulses stop once the leaves are still. If a leaf slowly drops from "up", use the lighter plywood. Setting `LEAF_RELEASE = False` also fixes it, at the cost of a buzzing servo.
4. **Power and timing.** `happy()` runs both leaves together with the head and blocks the main loop for about 2 s, which is fine for a docking reaction. With four servos on the pHAT, a brown-out would show up as a reset or jerk during `happy()`. Watch for that with the 5 V / 3 A supply.
5. **The servo mount is not in the CAD.** `cad/v1.py` has no leaf-servo holder, so it is not known where the two servos sit or which way their shafts point. The leaf assumes the shaft points forward, so the leaf moves in the same plane as the face. Ask the teammates how the servos are mounted, or add a holder to the stem CAD.

## Not verified

- Horn dimensions (assumed), material, kerf and fit: nothing has been cut.
- Leaf length against the real flower: chosen from the flower's size (head petals 160 mm across, pot 160 mm), not tried on it.
- Everything about the teammates' branch above is read from the code, not run on the Pi.
