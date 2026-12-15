#!/usr/bin/env python3
"""Hold Space in a focused macOS window to use the F103 button mailbox."""

import argparse
import ctypes
import signal
import struct
import sys
from contextlib import contextmanager, nullcontext
from time import monotonic


BOOT_ADDR = 0x20004FF4
COMMAND_ADDR = 0x20004FFC
MAGIC = 0x364B3242
CH12_MAGIC = 0x434B3242
POLL_MS = 20
MAX_GAP = 0.050
NEUTRAL_TIME = 0.050
PRESS_TIME = 0.020


class Mailbox:
    def __init__(self, link):
        self.link = link
        self.magic = MAGIC
        self.last_word = None

    def send(self, sample_pressed):
        boot, magic, previous = struct.unpack("<III", bytes(self.link.read_mem32(BOOT_ADDR, 12, 0, 0)))
        if magic != self.magic or not 0 < boot <= 0xFFFFFF:
            raise RuntimeError("No matching channel mailbox: check the running image and RC ownership.")
        if self.last_word is not None and (boot != self.last_word >> 8 or previous != self.last_word):
            raise RuntimeError("Keyboard mailbox changed (target restarted or another sender wrote it).")

        # One aligned write: a reset after the read cannot retag this command for the new boot.
        sequence = (previous + 2) & 0xFE
        pressed = sample_pressed()
        word = (boot << 8) | sequence | int(pressed)
        self.link.write_mem32(COMMAND_ADDR, struct.pack("<I", word), 0, 0)
        self.last_word = word
        return pressed


@contextmanager
def open_stlink(serial):
    try:
        from pyocd.probe.stlink.stlink import STLink
        from pyocd.probe.stlink.usb import STLinkUSBInterface
    except ImportError as exc:
        raise RuntimeError("Install pyOCD with 'python3 -m pip install pyocd' and libusb if needed.") from exc

    devices = STLinkUSBInterface.get_all_connected_devices()
    if serial is not None:
        devices = [device for device in devices if device.serial_number == serial]
    if not devices:
        raise RuntimeError("No matching ST-LINK detected; check USB and libusb.")
    if len(devices) != 1:
        ids = ", ".join(device.serial_number for device in devices)
        raise RuntimeError(f"Multiple ST-LINK probes; select one with --serial ({ids}).")

    # No pyOCD target session: target classes can write debug registers even in attach mode.
    device = devices[0]
    link = STLink(device)
    try:
        link.open()
        link.enter_debug(STLink.Protocol.SWD)
        link.open_ap(0)
        yield Mailbox(link)
    finally:
        if device.is_open:
            try:
                link.enter_idle()
            except (OSError, RuntimeError) as exc:
                print(f"Could not leave ST-LINK debug mode: {exc}", file=sys.stderr)
            finally:
                device.close()


class Deadman:
    def __init__(self):
        self.last_sample = None
        self.disarm()

    def disarm(self):
        self.neutral_since = None
        self.pressed_since = None
        self.neutral = False
        self.armed = False

    def sample(self, now, focused, key_down):
        if not focused or self.last_sample is None or now - self.last_sample > MAX_GAP:
            self.disarm()
        self.last_sample = now
        self.neutral = focused and not key_down
        if not self.armed:
            if not self.neutral:
                self.neutral_since = None
            elif self.neutral_since is not None and now - self.neutral_since >= NEUTRAL_TIME:
                self.armed = True
        if not self.armed or not key_down:
            self.pressed_since = None
            return False
        if self.pressed_since is None:
            self.pressed_since = now
        return now >= self.pressed_since + PRESS_TIME

    def sent(self, now):
        if self.neutral and self.neutral_since is None:
            self.neutral_since = now


def mac_keyboard():
    quartz = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
    key_state = quartz.CGEventSourceKeyState
    key_state.argtypes = (ctypes.c_int32, ctypes.c_uint16)
    key_state.restype = ctypes.c_bool
    flags_state = quartz.CGEventSourceFlagsState
    flags_state.argtypes = (ctypes.c_int32,)
    flags_state.restype = ctypes.c_uint64
    hid_system = 1  # kCGEventSourceStateHIDSystemState
    space = 0x31  # kVK_Space
    shortcut_modifiers = 0x001E0000  # Shift, Control, Option, Command

    # Sample the physical key rather than relying on repeat events or receiving KeyRelease.
    return lambda: (not (flags_state(hid_system) & shortcut_modifiers), key_state(hid_system, space))


def run_window(tk, mailbox, keyboard):
    stopping = False

    def stop(_signum, _frame):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    root = tk.Tk()
    root.title(("F103 Keyboard — CH12" if mailbox.magic == CH12_MAGIC else "F103 Keyboard — CH6")
               if mailbox else "F103 Keyboard — Dry Run (No Hardware)")
    tk.Label(root, text="Click this window, then hold Space to drive. Release to stop.\nEscape closes the window.",
             padx=20, pady=12).pack()
    status = tk.Label(root, text="Waiting for focus", padx=20, pady=12)
    status.pack()
    root.protocol("WM_DELETE_WINDOW", root.quit)
    root.createcommand("tk::mac::Quit", root.quit)
    root.bind("<Escape>", lambda _event: root.quit())
    root.focus_set()

    gate = Deadman()
    active = False
    focused = False
    failure = None
    last_message = "Waiting for focus"

    def activate(_event):
        nonlocal active
        active = True

    def deactivate(_event):
        nonlocal active
        active = False
        gate.disarm()

    root.bind("<Activate>", activate)
    root.bind("<Deactivate>", deactivate)
    root.bind("<FocusOut>", lambda _event: gate.disarm())
    root.bind("<Unmap>", deactivate)

    def sample():
        nonlocal focused
        plain_key, key_down = keyboard()
        focused = active and root.focus_get() is root
        return gate.sample(monotonic(), not stopping and focused and plain_key, key_down)

    def tick():
        nonlocal failure, last_message
        if stopping:
            root.quit()
            return
        try:
            pressed = mailbox.send(sample) if mailbox else sample()
        except (OSError, RuntimeError, tk.TclError) as exc:
            failure = exc
            root.quit()
            return
        gate.sent(monotonic())
        if pressed:
            message = "Pressed"
        elif not focused:
            message = "Waiting for focus"
        elif gate.armed:
            message = "Released — ready"
        else:
            message = "Release Space and any modifiers to enable"
        if message != last_message:
            status.configure(text=message)
            last_message = message
        root.after(POLL_MS, tick)

    root.after(0, tick)
    try:
        root.mainloop()
    finally:
        try:
            if failure is None and mailbox and (mailbox.last_word or 0) & 1:
                mailbox.send(lambda: False)
        finally:
            root.destroy()
    if failure is not None:
        raise failure


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="open the real keyboard window without accessing USB")
    mode.add_argument("--serial", help="select an ST-LINK by serial number when more than one is attached")
    parser.add_argument("--ch12", action="store_true", help="accept only the volatile CH12 bench image")
    args = parser.parse_args()
    if sys.platform != "darwin":
        parser.error("this keyboard sender requires macOS")
    try:
        import tkinter as tk
    except ImportError:
        parser.exit(1, "Tkinter is required; use a macOS Python build with Tk support.\n")
    try:
        keyboard = mac_keyboard()
        with (nullcontext() if args.dry_run else open_stlink(args.serial)) as mailbox:
            if args.ch12 and mailbox:
                mailbox.magic = CH12_MAGIC
            run_window(tk, mailbox, keyboard)
    except (OSError, RuntimeError, tk.TclError) as exc:
        parser.exit(1, f"Keyboard sender stopped: {exc}\n")


if __name__ == "__main__":
    main()
