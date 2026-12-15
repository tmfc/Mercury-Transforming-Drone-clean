"""Exercise a built f103-button.bin with Unicorn 2; no board or probe is used."""

import argparse
from pathlib import Path
import struct
import sys
from typing import NamedTuple
import unittest

from unicorn import Uc, UC_ARCH_ARM, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_MODE_MCLASS, UC_MODE_THUMB
from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_SP, UC_ARM_REG_XPSR, UC_CPU_ARM_CORTEX_M3


DEFAULT_IMAGE = Path(__file__).parent / "build" / "f103-button.bin"
FLASH, SRAM = 0x08000000, 0x20000000
MAILBOX_EPOCH, MAILBOX_MAGIC, MAILBOX_COMMAND = 0x20004FF4, 0x20004FF8, 0x20004FFC
MAGIC = 0x364B3242
GPIOA, GPIOB = 0x40010800, 0x40010C00
ODR, BSRR, BRR = 0x0C, 0x10, 0x14
TIM2, TIM3 = 0x40000000, 0x40000400
USART1 = 0x40013800
SYS_STATUS, RC_CHANNELS = 1, 65
PWM_COUNTS = 8000


class MotorOutput(NamedTuple):
    compare: int
    enabled: bool
    reverse: bool


STOP = MotorOutput(PWM_COUNTS, False, False)
STOP_REVERSE = MotorOutput(PWM_COUNTS, False, True)
FORWARD_25 = MotorOutput(6000, True, False)
REVERSE_25 = MotorOutput(6000, True, True)


class Board:
    model = UC_CPU_ARM_CORTEX_M3
    stack_top = 0x20004FF0
    ram_size = 20 * 1024
    uart = USART1
    timer = TIM3
    timer_mask = 0xFFFF
    gpio_base = 0x40010000
    odr, bsrr, brr = ODR, BSRR, BRR

    def __init__(self, image, *, sram=None):
        stack, reset = struct.unpack_from("<II", image)
        base = SRAM if SRAM <= reset - 1 < SRAM + len(image) else FLASH
        if stack != self.stack_top or not reset & 1 or not base <= reset - 1 < base + len(image):
            raise ValueError(f"unexpected image: initial SP={stack:#010x}, reset={reset:#010x}")

        self.cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        self.cpu.ctl_set_cpu_model(self.model)
        self.cpu.mem_map(FLASH, 64 * 1024)
        self.cpu.mem_map(SRAM, self.ram_size)
        if sram is not None:
            self.cpu.mem_write(SRAM, bytes(sram))
        self.cpu.mem_map(0x40000000, self.gpio_base - 0x40000000)
        self.gpio_page = bytearray(0x1000)
        self.cpu.mmio_map(self.gpio_base, len(self.gpio_page), self.gpio_read, None, self.gpio_write, None)
        self.cpu.mem_map(self.gpio_base + 0x1000, 0x40024000 - self.gpio_base - 0x1000)
        self.cpu.mem_write(base, image)
        self.cpu.reg_write(UC_ARM_REG_SP, stack)
        self.cpu.reg_write(UC_ARM_REG_XPSR, 1 << 24)  # Reset into Thumb state.
        self.cpu.reg_write(UC_ARM_REG_PC, reset)

        self.time_us = 0
        self.key_seq = 0
        self.frame_seq = 0
        self.published_with = []
        self.init_board()
        self.write(self.uart, 0xC0)  # TXE and TC, no incoming byte.
        self.cpu.hook_add(UC_HOOK_MEM_READ, self.uart_poll, begin=self.uart, end=self.uart)
        self.cpu.hook_add(UC_HOOK_MEM_READ, self.uart_read, begin=self.uart + 4, end=self.uart + 4)
        self.advance(2)

    def init_board(self):
        self.set_button(False)
        for port in (GPIOA, GPIOB):
            self.write(port, 0x44444444)  # CRL/CRH reset to floating inputs.
            self.write(port + 4, 0x44444444)
        self.cpu.hook_add(UC_HOOK_MEM_WRITE, self.magic_write, begin=MAILBOX_MAGIC, end=MAILBOX_MAGIC)

    def read(self, address):
        return struct.unpack("<I", self.cpu.mem_read(address, 4))[0]

    def write(self, address, value):
        self.cpu.mem_write(address, struct.pack("<I", value))

    def gpio_read(self, _cpu, offset, size, _data):
        return int.from_bytes(self.gpio_page[offset:offset + size], "little")

    def gpio_write(self, _cpu, offset, size, value, _data):
        self.gpio_page[offset:offset + size] = value.to_bytes(size, "little")
        register = offset % 0x400
        if register in (self.bsrr, self.brr):
            latch = offset - register + self.odr
            odr = self.gpio_read(None, latch, 4, None)
            odr = (odr & ~(value >> 16)) | (value & 0xffff) if register == self.bsrr else odr & ~value
            self.gpio_page[latch:latch + 4] = odr.to_bytes(4, "little")

    def uart_poll(self, cpu, _access, _address, _size, _value, _data):
        self.polls += 1
        if self.polls == 3:
            cpu.emu_stop()

    def uart_read(self, _cpu, _access, _address, _size, _value, _data):
        self.write(self.uart, 0xC0)  # Reading DR after SR consumes RXNE.

    def magic_write(self, _cpu, _access, _address, _size, value, _data):
        if value == MAGIC:
            self.published_with.append(self.read(MAILBOX_COMMAND))

    def advance_us(self, duration_us):
        # Yield at the UART poll on a completed loop, not at an arbitrary Thumb
        # instruction: restarting Unicorn inside a conditional IT block is unsafe.
        while duration_us:
            step = min(duration_us, 1000)
            duration_us -= step
            self.time_us += step
            if self.read(self.timer) & 1:
                self.write(self.timer + 0x24, self.time_us & self.timer_mask)
            self.polls = 0
            self.cpu.emu_start(self.cpu.reg_read(UC_ARM_REG_PC) | 1, 0, count=8000)
            if self.polls != 3:
                raise AssertionError("controller stopped polling the UART")

    def advance(self, duration_ms):
        self.advance_us(duration_ms * 1000)

    def set_button(self, pressed):
        self.write(GPIOA + 0x08, (1 << 10) | (0 if pressed else 1 << 8))

    def key_word(self, pressed):
        self.key_seq += 1
        self.write(MAILBOX_COMMAND, self.read(MAILBOX_EPOCH) << 8 | (self.key_seq & 127) << 1 | pressed)

    def hold_key(self, pressed, duration_ms):
        while duration_ms:
            self.key_word(pressed)
            step = min(duration_ms, 40)
            self.advance(step)
            duration_ms -= step

    def send(self, msg_id, payload, *, corrupt=False, v2=False, truncate=0, sysid=1, compid=1, signature=None):
        if v2:
            payload = payload.rstrip(b"\0") or b"\0"
            header = bytes((len(payload), int(signature is not None), 0, self.frame_seq, sysid, compid, msg_id, 0, 0))
        else:
            header = bytes((len(payload), self.frame_seq, sysid, compid, msg_id))
        self.frame_seq = (self.frame_seq + 1) & 0xFF
        crc = 0xFFFF
        extra = {SYS_STATUS: 124, RC_CHANNELS: 118}[msg_id]
        for byte in header + payload + bytes((extra,)):
            crc ^= byte
            for _ in range(8):
                crc = (crc >> 1) ^ (0x8408 if crc & 1 else 0)
        if corrupt:
            crc ^= 0x8000
        packet = (b"\xfd" if v2 else b"\xfe") + header + payload + struct.pack("<H", crc)
        if signature is not None:
            packet += signature
        for byte in packet[:len(packet) - truncate]:
            self.write(self.uart + 4, byte)
            self.write(self.uart, 0xE0)
            self.advance_us(100)
            if self.read(self.uart) & 0x20:
                raise AssertionError("firmware did not consume the simulated UART byte")

    def send_health(self, **kwargs):
        receiver = 1 << 16
        payload = struct.pack("<III", receiver, receiver, receiver) + bytes(19)
        self.send(SYS_STATUS, payload, **kwargs)

    def send_rc(self, ch6, ch12, *, boot_ms=None, rssi=255, channels_count=18, **kwargs):
        if boot_ms is None:
            boot_ms = self.time_us // 1000
        channels = [1499] * 18
        channels[5], channels[11] = ch6, ch12
        payload = struct.pack("<I18HBB", boot_ms, *channels, channels_count, rssi)
        self.send(RC_CHANNELS, payload, **kwargs)

    def outputs(self):
        odr = self.read(GPIOB + ODR)
        return (
            MotorOutput(self.read(TIM2 + 0x3C), bool(odr & (1 << 11)), bool(odr & (1 << 12))),
            MotorOutput(self.read(TIM2 + 0x34), bool(odr & (1 << 0)), bool(odr & (1 << 1))),
        )


class F103ButtonAcceptance(unittest.TestCase):
    image_path = DEFAULT_IMAGE

    @classmethod
    def setUpClass(cls):
        cls.image = cls.image_path.read_bytes()

    def new_board(self):
        sram = bytearray(Board.ram_size)
        struct.pack_into("<I", sram, MAILBOX_COMMAND - SRAM, 0xFFFF0001)
        board = Board(self.image, sram=sram)
        self.assertEqual(board.published_with, [0], "the command must be cleared before publishing magic")
        self.assertEqual(board.read(MAILBOX_MAGIC), MAGIC)
        self.assertEqual(board.outputs(), (STOP, STOP))
        board.advance(1140)
        return board

    def assert_reversal(self, board, released_at_us, hold):
        elapsed_ms = (board.time_us - released_at_us) // 1000
        hold(990 - elapsed_ms)
        self.assertEqual(board.outputs(), (STOP, STOP), "direction changed before the 1 s braking interval")
        hold(25)
        settling = (MotorOutput(6000, False, True), STOP)
        self.assertEqual(board.outputs(), settling, "reverse DIR must be set while BRK stays low")
        hold(70)
        self.assertEqual(board.outputs(), settling, "BRK enabled before the 100 ms direction settle")
        hold(30)
        self.assertEqual(board.outputs(), (REVERSE_25, STOP))

    def test_physical_button_debounce_immediate_release_and_reversal(self):
        board = self.new_board()
        board.advance(30)
        board.set_button(True)
        board.advance(12)
        board.set_button(False)
        board.advance(30)
        self.assertEqual(board.outputs(), (STOP, STOP), "a short PA8 pulse must not run the motor")

        board.set_button(True)
        board.advance(19)
        self.assertEqual(board.outputs(), (STOP, STOP), "PA8 must be stable for at least 20 ms")
        board.advance(7)
        self.assertEqual(board.outputs(), (FORWARD_25, STOP))
        board.advance(270)
        self.assertEqual(board.outputs(), (FORWARD_25, STOP), "the mailbox timeout must not stop a physical hold")

        board.set_button(False)
        released_at = board.time_us
        board.advance(1)
        self.assertEqual(board.outputs(), (STOP, STOP), "release must immediately brake and idle PWM")
        board.advance(6)
        board.set_button(True)
        board.advance(31)
        self.assertEqual(board.outputs(), (STOP, STOP), "a brief release must not rearm the button")
        board.set_button(False)
        board.advance(30)
        board.set_button(True)
        self.assert_reversal(board, released_at, board.advance)
        board.set_button(False)
        board.advance(1)
        self.assertEqual(board.outputs(), (STOP_REVERSE, STOP))

    def test_mailbox_release_press_reversal_and_heartbeat_timeout(self):
        board = self.new_board()
        board.hold_key(True, 80)
        self.assertEqual(board.outputs(), (STOP, STOP), "pressed heartbeats alone must not arm the mailbox")
        board.hold_key(False, 80)
        board.key_word(True)
        board.advance(21)
        self.assertEqual(board.outputs(), (STOP, STOP), "a single pressed heartbeat cannot enable drive")
        board.key_word(True)
        board.advance(5)
        self.assertEqual(board.outputs(), (FORWARD_25, STOP))
        board.hold_key(True, 320)
        self.assertEqual(board.outputs(), (FORWARD_25, STOP), "changing pressed heartbeats must maintain drive")

        board.key_word(False)
        released_at = board.time_us
        board.advance(1)
        self.assertEqual(board.outputs(), (STOP, STOP))
        board.hold_key(False, 60)
        self.assert_reversal(board, released_at, lambda ms: board.hold_key(True, ms))

        board.key_word(True)
        board.advance(240)
        self.assertEqual(board.outputs(), (REVERSE_25, STOP), "a heartbeat must lease drive for 250 ms")
        board.advance(15)
        self.assertEqual(board.outputs(), (STOP_REVERSE, STOP), "an unchanged pressed word must expire")
        board.hold_key(True, 80)
        self.assertEqual(board.outputs(), (STOP_REVERSE, STOP), "heartbeat recovery needs a release before rearming")

    def test_first_valid_rc_message_withdraws_local_control(self):
        for first_message in (SYS_STATUS, RC_CHANNELS):
            with self.subTest(first_message=first_message):
                board = self.new_board()
                board.advance(30)
                board.set_button(True)
                board.advance(30)
                self.assertEqual(board.outputs(), (FORWARD_25, STOP))
                send = board.send_health if first_message == SYS_STATUS else lambda **kw: board.send_rc(1499, 1499, **kw)
                send(corrupt=True)
                self.assertEqual(board.read(MAILBOX_MAGIC), MAGIC)
                self.assertEqual(board.outputs(), (FORWARD_25, STOP), "bad CRC must not claim the motors")
                send()
                board.advance(1)
                self.assertEqual(board.read(MAILBOX_MAGIC), 0)
                self.assertEqual(board.outputs(), (STOP, STOP), "valid MAVLink must stop the held local button")

    def test_healthy_rc_drives_both_channels_and_loss_has_no_local_fallback(self):
        board = self.new_board()
        board.send_health()
        board.send_rc(1065, 1731)
        board.advance(10)
        self.assertEqual(board.outputs(), (STOP, STOP), "RC requires neutral qualification on both axes")
        for _ in range(3):
            board.send_rc(1499, 1499)
        board.send_rc(1065, 1731)
        board.advance(115)
        running = (MotorOutput(0, True, False), MotorOutput(4000, True, True))
        self.assertEqual(board.outputs(), running, "CH6 forward 100% and CH12 reverse 50% must be independent")
        board.advance(220)
        self.assertEqual(board.outputs(), running)
        board.advance(25)
        lost = (STOP, STOP_REVERSE)
        self.assertEqual(board.outputs(), lost, "350 ms RC sample loss must brake both motors and idle PWM")

        board.set_button(True)
        board.advance(35)
        self.assertEqual(board.outputs(), lost, "PA8 must remain disabled after RC loss")
        board.set_button(False)
        board.hold_key(False, 80)
        board.hold_key(True, 80)
        self.assertEqual(board.outputs(), lost, "mailbox must remain disabled after RC loss")
        self.assertEqual(board.read(MAILBOX_MAGIC), 0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, add_help=False)
    parser.add_argument("--image", type=Path, default=DEFAULT_IMAGE, help="existing f103-button.bin")
    options, unittest_args = parser.parse_known_args()
    F103ButtonAcceptance.image_path = options.image
    unittest.main(argv=[sys.argv[0], *unittest_args])
