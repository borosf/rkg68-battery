# RKG68 battery reader

Windows command-line app that reads the battery level of a Royal Kludge
RKG68 keyboard over its wired USB-C connection.

## Why USB-C only

The RKG68 exposes its configuration channel (65-byte HID feature reports,
report ID `0x0A`) only in wired mode. The 2.4G dongle (`25A7:FA70`) presents
itself as a generic receiver with no battery protocol, and stock Bluetooth
firmware reports no percentage either. So: plug the cable in.

## Install

```
pip install hidapi
```

## Use

```
python rkg68battery.py get
```

Reads feature report `0x0A` and highlights any byte that looks like a
battery percentage.

### If the reading is ambiguous

This board generation has no publicly documented battery query command, so
the app can capture the real one from the official RK software:

1. `python rkg68battery.py listen --seconds 60`
2. While it listens, open the official RK software and its battery screen.
3. Share the captured log — the battery command/response pair will be in it,
   and the `get` command can then report the exact percentage.

### Manual experiments

```
python rkg68battery.py send --payload "01 01 02 29 01"
```

Sends a raw payload on the configuration channel and prints any reply
(reported IDs are already prefixed automatically).

## Recognized hardware

| Connection          | IDs            | Battery support          |
|---------------------|----------------|--------------------------|
| Wired (RKG68)       | `258A:0049`/`00E7`/`013A` | via config channel |
| Wired (RK68/RK855)  | `0C45:8018`    | via config channel       |
| 2.4G dongle         | `25A7:FA70`/`FA61` | none — cable required |

## Notes

- Send rate is gentle on purpose: the firmware does not tolerate rapid-fire
  feature reports (~20 ms minimum between commands).
- This is unofficial software, not affiliated with Royal Kludge.
