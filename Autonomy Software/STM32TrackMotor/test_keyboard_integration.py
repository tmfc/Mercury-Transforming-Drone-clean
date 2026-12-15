"""Drive the compiled F103 firmware through the keyboard sender's actual SRAM protocol."""

import unittest

from f103_keyboard import BOOT_ADDR, COMMAND_ADDR, Deadman, Mailbox
from test_f103_button import DEFAULT_IMAGE, FORWARD_25, SRAM, STOP, Board


class BoardLink:
    def __init__(self, board):
        self.board = board

    def read_mem32(self, address, size, _apsel, _csw):
        return self.board.cpu.mem_read(address, size)

    def write_mem32(self, address, data, _apsel, _csw):
        self.board.cpu.mem_write(address, data)


class KeyboardIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = DEFAULT_IMAGE.read_bytes()

    def setUp(self):
        self.board = Board(self.image)
        self.board.advance(1140)
        self.link = BoardLink(self.board)
        self.mailbox = Mailbox(self.link)
        self.gate = Deadman()
        for _ in range(4):
            self.sample(False)
            self.board.advance(20)

    def sample(self, down):
        now = self.board.time_us / 1_000_000
        pressed = self.mailbox.send(lambda: self.gate.sample(now, True, down))
        self.gate.sent(now)
        return pressed

    def first_pressed_word(self):
        self.assertFalse(self.sample(True))
        self.board.advance(23)
        self.assertTrue(self.sample(True))

    def test_tap_released_before_next_poll_never_sends_press(self):
        self.sample(True)
        # Space is released between polls; the MCU sees only the first sample for 30 ms.
        self.board.advance(30)
        self.assertEqual(self.board.read(COMMAND_ADDR) & 1, 0)
        self.assertEqual(self.board.outputs(), (STOP, STOP))
        self.sample(False)
        self.board.advance(30)
        self.assertEqual(self.board.outputs(), (STOP, STOP))

    def test_disconnect_after_one_pressed_word_cannot_start_or_shorten_pa8_debounce(self):
        self.first_pressed_word()
        self.board.advance(30)
        self.assertEqual(self.board.outputs(), (STOP, STOP))
        self.board.set_button(True)
        self.board.advance(12)
        self.assertEqual(self.board.outputs(), (STOP, STOP))
        self.board.set_button(False)
        self.board.advance(205)  # Still inside the 250 ms heartbeat lease.
        self.assertEqual(self.board.outputs(), (STOP, STOP))
        self.board.advance(10)
        self.board.hold_key(True, 80)
        self.assertEqual(self.board.outputs(), (STOP, STOP), "reconnection requires a fresh release")

    def test_early_heartbeat_does_not_turn_into_confirmation_with_age(self):
        self.first_pressed_word()
        self.board.advance(19)
        self.assertTrue(self.sample(True))
        self.board.advance(30)
        self.assertEqual(self.board.outputs(), (STOP, STOP))
        self.assertTrue(self.sample(True))
        self.board.advance(5)
        self.assertEqual(self.board.outputs(), (FORWARD_25, STOP))

    def test_confirmed_hold_runs_ch6_until_first_release_sample(self):
        self.first_pressed_word()
        self.board.advance(25)
        self.assertEqual(self.board.outputs(), (STOP, STOP))
        self.assertTrue(self.sample(True))
        self.board.advance(5)
        self.assertEqual(self.board.outputs(), (FORWARD_25, STOP))
        self.assertFalse(self.sample(False))
        self.board.advance(1)
        self.assertEqual(self.board.outputs(), (STOP, STOP))

    def test_reset_between_read_and_neutral_write_does_not_arm_new_boot(self):
        old_boot = self.board.read(BOOT_ADDR)

        def reset_before_write():
            sram = bytes(self.board.cpu.mem_read(SRAM, 20 * 1024))
            self.board = self.link.board = Board(self.image, sram=sram)
            return False

        self.mailbox.send(reset_before_write)
        self.board.advance(1140)
        self.assertNotEqual(self.board.read(BOOT_ADDR), old_boot)
        self.assertEqual(self.board.read(COMMAND_ADDR), self.mailbox.last_word,
                         "the late write really did overwrite the cleared command")
        with self.assertRaisesRegex(RuntimeError, "target restarted"):
            self.mailbox.send(lambda: True)

        # Even correctly tagged pressed heartbeats must not inherit the stale release.
        self.board.hold_key(True, 80)
        self.assertEqual(self.board.outputs(), (STOP, STOP))
        self.board.hold_key(False, 40)
        self.board.hold_key(True, 80)
        self.assertEqual(self.board.outputs(), (FORWARD_25, STOP))

    def test_rc_takeover_between_read_and_confirmation_prevents_drive(self):
        self.first_pressed_word()
        self.board.advance(25)

        def take_over_before_write():
            self.board.send_health()
            return True

        self.mailbox.send(take_over_before_write)
        self.board.advance(10)
        self.assertEqual(self.board.outputs(), (STOP, STOP))
        with self.assertRaises(RuntimeError):
            self.mailbox.send(lambda: False)


if __name__ == "__main__":
    unittest.main()
