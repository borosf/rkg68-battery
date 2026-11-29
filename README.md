# RKG68 battery reader

Windows command-line app that reads the battery level of a Royal Kludge
RKG68 keyboard over its wired USB-C connection.

## Investigation result (hardware-tested)

Tested against an RKG68 (`258A:0049`, tri-mode RGB, S/N starting with `2`),
before and after a firmware update to the latest G68 package:

- The board is **write-only**: no HID feature report is readable on any
  report ID, on any interface (`probe`). This matches the RK84 protocol
  analysis (keylume): the vendor app never calls `HidD_GetFeature`.
- The board pushes **no status/battery input reports** on any interface,
  including replug, power-cycle, and mode toggles (`listen`).
- The vendor's own configuration software for the G68 shows **no battery
  level anywhere**, on current firmware.

Conclusion: this firmware generation never reports battery data over
wired USB, and no update available for it changes that. Battery percentage
is not obtainable from this board; the spacebar charging LED is the only
indicator. The tool remains useful as a diagnostic (`fwinfo`, `probe`,
`listen`) and will report a level automatically if a future firmware
revision starts exposing one.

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

This board generation has no publicly documented battery query command.

1. `python rkg68battery.py probe` — scans report IDs 0x00-0x1F for readable
   ones. Run it, note candidate bytes in 0-100, charge for 30 minutes, run it
   again: the byte that moved is the battery level.

## Capturing the official software's exchange

Windows HID feature reports are not broadcast: another app cannot overhear
the RK software talking to the keyboard. To see its battery query, capture at
the USB level:

1. Install [USBPcap](https://usbpcap.com/) and Wireshark.
2. Start a USBPcap capture on the hub/port with the keyboard (wired).
3. Open the official RK software and its battery screen.
4. Stop the capture and filter for `usb.capdata` / SET_FEATURE and
   GET_FEATURE packets on the keyboard device.
5. The 65-byte `0A ...` packet sent before the battery number appears is the
   query; the reply contains the level.

Share the packet bytes and the exact query/response pair gets built into
`get`.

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
