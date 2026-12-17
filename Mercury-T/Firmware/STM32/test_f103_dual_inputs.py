"""Exercise the actual f103-dual-b8-b9.bin against independent PB8/PB9 inputs."""
from pathlib import Path
import unittest

from test_f103_button import Board, GPIOB, FORWARD_25, REVERSE_25, STOP, STOP_REVERSE


class DualInputs(unittest.TestCase):
    def setUp(self):
        self.board = Board((Path(__file__).parent / 'build/f103-dual-b8-b9.bin').read_bytes())

    def check(self, b8, b9, ms, ch6, ch12):
        self.board.write(GPIOB + 8, b8 << 8 | b9 << 9)
        self.board.advance(ms)
        self.assertEqual(self.board.outputs(), (ch6, ch12))

    def test_direction_and_release_belong_only_to_the_selected_channel(self):
        self.check(0, 0, 1140, STOP, STOP)
        self.check(1, 0, 40, FORWARD_25, STOP)
        self.check(0, 0, 1, STOP, STOP)
        self.check(0, 1, 80, STOP, FORWARD_25)
        self.check(1, 1, 500, STOP, FORWARD_25)  # CH6 brake interval, CH12 uninterrupted.
        self.check(1, 1, 650, REVERSE_25, FORWARD_25)
        self.check(1, 0, 1, REVERSE_25, STOP)
        self.check(1, 0, 40, REVERSE_25, STOP)
        self.check(1, 1, 1150, REVERSE_25, REVERSE_25)
        self.check(0, 0, 1, STOP_REVERSE, STOP_REVERSE)

    def test_press_during_reset_hold_is_not_queued(self):
        self.check(0, 0, 400, STOP, STOP)
        self.check(1, 1, 500, STOP, STOP)
        self.check(1, 1, 300, STOP, STOP)
        self.check(0, 0, 40, STOP, STOP)
        self.check(1, 1, 40, FORWARD_25, FORWARD_25)

    def test_held_at_start_cannot_arm_by_releasing_other_input(self):
        self.check(1, 1, 1140, STOP, STOP)
        self.check(0, 1, 40, STOP, STOP)
        self.check(1, 1, 50, FORWARD_25, STOP)
        self.check(1, 0, 40, FORWARD_25, STOP)
        self.check(1, 1, 50, FORWARD_25, FORWARD_25)
        self.board.send_health()  # Valid MAVLink withdraws both local inputs.
        self.check(1, 1, 900, STOP, STOP)


if __name__ == '__main__':
    unittest.main()
