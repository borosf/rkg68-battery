#!/usr/bin/env python3
"""RKG68 battery reader.

Talks to the Royal Kludge RKG68 keyboard over its wired USB-C configuration
channel (HID feature reports, report ID 0x0A) and reports the battery level.

The RKG68 firmware does not document a battery query command. Two workflows:

  get      Safely reads feature report 0x0A and scans it for a battery level.
  listen   Records all traffic on the configuration channel so you can capture
           the battery command used by the official RK software (run their app,
           open the battery screen, stop the listener, send me the log).

The 2.4G dongle (25A7:FA70) has no battery protocol; plug the cable in.
"""

import argparse
import sys
import time

try:
    import hid
except ImportError:
    print("hidapi is missing. Install it with:\n    pip install hidapi")
    sys.exit(1)

REPORT_ID = 0x0A
REPORT_LEN = 65

WIRED_IDS = {
    (0x258A, 0x0049): "RKG68 (258A:0049)",
    (0x258A, 0x00E7): "RKG68 variant (258A:00E7)",
    (0x258A, 0x013A): "RKG68 variant (258A:013A)",
    (0x0C45, 0x8018): "RK68/RK855 Sonix (0C45:8018)",
}
DONGLE_IDS = {
    (0x25A7, 0xFA70): "2.4G Wireless Receiver (no battery protocol on the dongle)",
    (0x25A7, 0xFA61): "2.4G Wireless Receiver",
}
NAME_MATCHES = ("rk-g68", "rkg68", "rk68", "rk837", "rk855")


def hexdump(data):
    return " ".join(f"{b:02X}" for b in data)


def find_devices():
    wired, dongles = [], []
    for info in hid.enumerate():
        key = (info["vendor_id"], info["product_id"])
        name = (info.get("product_string") or "").lower()
        if key in WIRED_IDS or any(m in name for m in NAME_MATCHES):
            wired.append(info)
        elif key in DONGLE_IDS:
            dongles.append(info)
    return wired, dongles


def open_config_interface(devices):
    """Prefer the interface that accepts 65-byte feature reports
    (usage page 0x01 / usage 0x80 on the G68)."""
    for info in devices:
        if info.get("usage_page") == 0x01 and info.get("usage") == 0x80:
            return info
    for info in devices:
        return info
    return None


def open_path(path):
    dev = hid.device()
    dev.open_path(path)
    return dev


def send_feature(dev, report_id, payload, length=2050):
    report = bytearray(length)
    report[0] = report_id
    report[1 : 1 + len(payload)] = payload
    return dev.send_feature_report(bytes(report))


def send(dev, payload):
    report = bytearray(REPORT_LEN)
    report[0] = REPORT_ID
    report[1 : 1 + len(payload)] = payload
    return dev.send_feature_report(bytes(report))


def cmd_handshake(infos):
    """Replicates the updater's exchange (from disassembly of
    K916RK837Three-modeS10.19):
        SET_FEATURE 05 52 F0 FC 04
        GET_FEATURE 05 72 ... -> reply[2] should be 0x61 (ack)
    The board only answers reads after this command."""
    def devset():
        return {(i["vendor_id"], i["product_id"], i.get("interface_number"),
                 i.get("usage_page"), i.get("usage"), i.get("serial_number"))
                for i in hid.enumerate()}

    before = devset()
    print(f"Baseline: {len(before)} HID device entries.")
    sent = False
    for info in infos:
        label = (f"if{info.get('interface_number')} "
                 f"pg{info.get('usage_page'):04X}:us{info.get('usage'):04X}")
        try:
            dev = open_path(info["path"])
        except OSError as e:
            print(f"{label}: open failed ({e})")
            continue
        try:
            send_feature(dev, 0x05, bytes([0x52, 0xF0, 0xFC, 0x04]))
            sent = True
            print(f"{label}: command sent (05 52 F0 FC 04)")
            break
        except OSError as e:
            print(f"{label}: send failed ({e})")
        finally:
            dev.close()
    if not sent:
        print("Could not send the update-mode command.")
        return 1
    print("\nWatching the USB bus for 10s for re-enumeration...")
    newcomers = set()
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        time.sleep(0.5)
        now = devset()
        new = now - before
        for n in new - newcomers:
            newcomers.add(n)
            print(f"  NEW DEVICE: {n[0]:04X}:{n[1]:04X} if{n[2]} "
                  f"pg{n[3]:04X}:us{n[4]:04X}")
    if not newcomers:
        print("  nothing re-enumerated.")
    print("\nIf a new device appeared, that is the bootloader/update identity")
    print("the updater talks to. Unplug + flip the power switch to leave that mode.")
    return 0
    if not entered:
        print("No interface answered the updater handshake.")
    print("\nIf the keyboard stopped typing, unplug it and flip the power")
    print("switch to recover. Then rerun this command with a fresh read.")
    return 0




LAST_ERROR = None


def get_feature(dev, report_id=REPORT_ID):
    global LAST_ERROR
    try:
        return dev.get_feature_report(report_id, REPORT_LEN)
    except OSError as e:
        LAST_ERROR = f"report ID 0x{report_id:02X}: {e}"
        return None


def read_feature_raw(dev, report_id, length=2050):
    """Windows HidD_GetFeature fails if the buffer is smaller than the
    board's declared feature report size, so read big."""
    try:
        return dev.get_feature_report(report_id, length), None
    except OSError as e:
        return None, e


def cmd_list():
    print("All HID devices on the system:")
    for info in hid.enumerate():
        print(f"  {info['vendor_id']:04X}:{info['product_id']:04X} "
              f"if{info.get('interface_number')} "
              f"pg{info.get('usage_page', 0):04X}:us{info.get('usage', 0):04X} "
              f"rel={info.get('release_number', 0):04X} "
              f"{info.get('manufacturer_string') or ''!r} "
              f"{info.get('product_string') or ''!r}")
    return 0


def cmd_fwinfo(infos):
    print("HID descriptors (read-only, no writes to the keyboard):")
    for info in infos:
        print(f"\ninterface={info.get('interface_number')} "
              f"usage_page={info.get('usage_page'):04X} usage={info.get('usage'):04X}")
        print(f"  vendor: {info['vendor_id']:04X}:{info['product_id']:04X} "
              f"release: 0x{info.get('release_number', 0):04X}")
        print(f"  manufacturer: {info.get('manufacturer_string')!r}")
        print(f"  product:      {info.get('product_string')!r}")
        print(f"  serial:       {info.get('serial_number')!r}")
    print("\nSave this output; compare it after a firmware update.")
    return 0


def cmd_get(dev):
    for rid in (0x05, REPORT_ID, 0x00):
        data, err = read_feature_raw(dev, rid)
        if data:
            print(f"Feature report 0x{rid:02X} ({len(data)} bytes): {hexdump(data)}")
            print("\nCandidate battery bytes (0-100 in the payload):")
            hits = [f"byte {i + 1} = {b}% (0x{b:02X})" for i, b in enumerate(data[1:]) if 0 < b <= 100]
            print("  " + "; ".join(hits) if hits else "  none found")
            print("\nCharge for 30 minutes and re-run: the byte that moved is the level.")
            return 0
    print("No feature report answered even with large buffers.")
    if err:
        print(f"HID error -> {err}")
    return 1


def cmd_listen(infos, seconds):
    print(f"Listening on ALL keyboard interfaces for {seconds}s...")
    print("This board is write-only on the config channel, so battery data, if any,")
    print("arrives as input reports on the vendor (0xFF00) collections.")
    print("While listening: replug the cable, toggle the power switch, charge,")
    print("or open the official RK software battery screen.")
    handles = []
    for info in infos:
        try:
            d = open_path(info["path"])
            d.set_nonblocking(True)
            label = (f"if{info.get('interface_number')} "
                     f"pg{info.get('usage_page'):04X}:us{info.get('usage'):04X}")
            handles.append((label, d))
        except OSError:
            pass
    if not handles:
        print("Could not open any interface.")
        return 1
    print(f"Watching {len(handles)} interface(s): " + ", ".join(l for l, _ in handles))
    deadline = time.monotonic() + seconds
    seen = 0
    while time.monotonic() < deadline:
        got = False
        for label, d in handles:
            try:
                data = d.read(64, timeout_ms=50)
            except OSError:
                data = []
            if data:
                got = True
                seen += 1
                ts = time.strftime("%H:%M:%S")
                print(f"[{ts}] {label} ({len(data)}B) {hexdump(data)}")
        if not got:
            time.sleep(0.05)
    for _, d in handles:
        d.close()
    print(f"\nCaptured {seen} report(s). Share this output to map the battery data.")
    return 0


def cmd_probe(dev):
    print("Reading feature reports on IDs 0x00-0x1F...")
    answered = 0
    for rid in range(0x00, 0x20):
        data, err = read_feature_raw(dev, rid)
        if data:
            answered += 1
            print(f"  0x{rid:02X} -> ({len(data)}B) {hexdump(data)}")
    if not answered:
        print("  none answered. Windows HID error on the last try:")
        print(f"  {err}")
        print("\nIf nothing is readable, the battery exchange has to be captured")
        print("at the USB level: USBPcap + Wireshark while the official RK")
        print("software shows its battery screen (see README 'Capturing').")
    else:
        print("\nLook for a byte in 0-100 that tracks your battery level;")
        print("charge for a while and re-run 'probe' to see which byte moved.")
    return 0


def cmd_send(infos, hexstr):
    payload = bytes.fromhex(hexstr.replace(" ", ""))
    print(f"Sending feature report: 0A {hexdump(payload)}")
    handles = []
    for info in infos:
        try:
            d = open_path(info["path"])
            d.set_nonblocking(True)
            label = (f"if{info.get('interface_number')} "
                     f"pg{info.get('usage_page'):04X}:us{info.get('usage'):04X}")
            handles.append((label, d))
        except OSError:
            pass
    config = next((d for _, d in handles), None)
    if config is None:
        print("Could not open the device.")
        return 1
    send(config, payload)
    print("Watching all interfaces for replies (2s)...")
    deadline = time.monotonic() + 2
    seen = 0
    while time.monotonic() < deadline:
        for label, d in handles:
            try:
                data = d.read(64, timeout_ms=50)
            except OSError:
                data = []
            if data:
                seen += 1
                print(f"  <- {label} ({len(data)}B) {hexdump(data)}")
    data = get_feature(config, REPORT_ID) or get_feature(config, 0x00)
    if data:
        print(f"Feature reply: {hexdump(data)}")
    for _, d in handles:
        d.close()
    if not seen:
        print("No input-report reply observed.")
    return 0


def main():
    p = argparse.ArgumentParser(description="RKG68 battery reader")
    p.add_argument("command", choices=["get", "probe", "listen", "send", "fwinfo", "handshake", "list"],
                   help="get: read status | probe: scan readable reports | "
                        "listen: capture traffic | send: raw experiment | "
                        "fwinfo: show descriptors | handshake: updater-style query")
    p.add_argument("--seconds", type=int, default=30, help="listen duration")
    p.add_argument("--payload", help="hex payload for 'send' (without report ID)")
    args = p.parse_args()

    wired, dongles = find_devices()
    if not wired:
        if dongles:
            print("Only the 2.4G dongle is present.")
            print("The dongle does not expose battery data; connect the keyboard")
            print("with the USB-C cable and rerun.")
        else:
            print("No RKG68 found. Plug it in via USB-C and rerun.")
        return 1

    for info in wired:
        print(f"Found: {info.get('product_string') or 'device'} "
              f"[{info['vendor_id']:04X}:{info['product_id']:04X}] "
              f"usage_page={info.get('usage_page')} usage={info.get('usage')} "
              f"interface={info.get('interface_number')}")

    if args.command in ("get", "probe"):
        target = open_config_interface(wired)
        try:
            dev = open_path(target["path"])
        except OSError as e:
            print(f"Could not open the device: {e}")
            return 1
        try:
            if args.command == "get":
                return cmd_get(dev)
            return cmd_probe(dev)
        finally:
            dev.close()

    if args.command == "fwinfo":
        return cmd_fwinfo(wired)
    if args.command == "handshake":
        return cmd_handshake(wired)
    if args.command == "list":
        return cmd_list()
    if args.command == "listen":
        return cmd_listen(wired, args.seconds)
    if args.command == "send":
        if not args.payload:
            print("'send' needs --payload HEX")
            return 1
        return cmd_send(wired, args.payload)


if __name__ == "__main__":
    sys.exit(main())
