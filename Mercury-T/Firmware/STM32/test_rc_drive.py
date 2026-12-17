"""Exercise the shared MAVLink receiver and drive interlocks on the F103 image."""

import struct
import unittest

from test_f103_button import Board, DEFAULT_IMAGE, FORWARD_25, MotorOutput, STOP, SYS_STATUS


CENTER, FORWARD = 1499, 1065
FULL = MotorOutput(0, True, False)
RUNNING = (FULL, FULL)
STOPPED = (STOP, STOP)


class RcDriveAcceptance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = DEFAULT_IMAGE.read_bytes()

    def new_board(self):
        board = Board(self.image)
        board.advance(1140)  # Boot hold plus a stable PA8 release before testing local takeover.
        return board

    def assert_drive(self, board, expected=RUNNING, **kwargs):
        board.send_rc(FORWARD, FORWARD, **kwargs)
        board.advance(5)
        self.assertEqual(board.outputs(), expected)

    def running(self, *, v2=False):
        board = self.new_board()
        board.send_health(v2=v2)
        for _ in range(3):
            board.send_rc(CENTER, CENTER, v2=v2)
        self.assert_drive(board, v2=v2)
        return board

    def test_only_unsigned_autopilot_frames_take_local_control(self):
        for v2 in (False, True):
            with self.subTest(v2=v2):
                board = self.new_board()
                board.set_button(True)
                board.advance(30)
                self.assertEqual(board.outputs(), (FORWARD_25, STOP))
                board.send_rc(CENTER, CENTER, sysid=2, v2=v2)
                board.send_health(compid=2, v2=v2)
                board.send_rc(CENTER, CENTER, corrupt=True, v2=v2)
                # Neither the signed message nor magic bytes in its signature may start a frame.
                board.send_health(v2=True, signature=b"\xfe\xff" + bytes(10) + b"\xfd")
                self.assertEqual(board.outputs(), (FORWARD_25, STOP))
                board.send_rc(CENTER, CENTER, v2=v2)
                self.assertEqual(board.outputs(), STOPPED)

    def test_missing_crc_high_byte_preserves_next_stop_frame(self):
        receiver = 1 << 16
        unhealthy = struct.pack("<III", receiver, receiver, 0) + bytes(19)
        for v2 in (False, True):
            for stop in ("unhealthy", "invalid"):
                with self.subTest(v2=v2, stop=stop):
                    board = self.running(v2=v2)
                    board.send_health(v2=v2, truncate=1)
                    if stop == "unhealthy":
                        board.send(SYS_STATUS, unhealthy, v2=v2)
                    else:
                        board.send_rc(FORWARD, FORWARD, rssi=0, v2=v2)
                    self.assertEqual(board.outputs(), STOPPED, "must brake before another RC frame arrives")

    def test_unhealthy_receiver_rejects_fresh_motion_until_rearmed(self):
        board = self.running()
        receiver = 1 << 16
        board.send(SYS_STATUS, struct.pack("<III", receiver, receiver, 0) + bytes(19))
        self.assertEqual(board.outputs(), STOPPED)
        self.assert_drive(board, STOPPED, rssi=255)
        board.send_health()
        self.assert_drive(board, STOPPED)
        for _ in range(3):
            board.send_rc(CENTER, CENTER)
        self.assert_drive(board)

    def test_zero_rssi_or_no_channels_requires_new_health_and_neutral(self):
        for v2 in (False, True):
            for loss in (dict(rssi=0), dict(channels_count=0)):
                with self.subTest(v2=v2, loss=loss):
                    board = self.running(v2=v2)
                    board.send_rc(FORWARD, FORWARD, v2=v2, **loss)
                    self.assertEqual(board.outputs(), STOPPED)
                    for _ in range(3):
                        board.send_rc(CENTER, CENTER, v2=v2)
                    self.assert_drive(board, STOPPED, v2=v2)
                    board.send_health(v2=v2)
                    self.assert_drive(board, STOPPED, v2=v2)
                    for _ in range(3):
                        board.send_rc(CENTER, CENTER, v2=v2)
                    self.assert_drive(board, v2=v2)

    def test_other_sources_cannot_renew_motion(self):
        board = self.running()
        for _ in range(4):
            board.advance(90)
            board.send_rc(FORWARD, FORWARD, sysid=2)
            board.send_rc(FORWARD, FORWARD, compid=2, v2=True)
        self.assertEqual(board.outputs(), STOPPED)

    def test_health_expires_independently_of_fresh_samples(self):
        board = self.new_board()
        board.send_health()
        health_at = board.time_us
        for _ in range(3):
            board.send_rc(CENTER, CENTER)
        for _ in range(3):
            self.assert_drive(board)
            board.advance(240)
        board.advance_us(health_at + 799000 - board.time_us)
        self.assertEqual(board.outputs(), RUNNING)
        board.advance(2)
        self.assertEqual(board.outputs(), STOPPED)

    def test_invalid_or_missing_channel_only_relocks_that_axis(self):
        board = self.running()
        board.send_rc(0xffff, FORWARD)
        self.assertEqual(board.outputs(), (STOP, FULL))
        self.assert_drive(board, (STOP, FULL))
        for _ in range(3):
            board.send_rc(CENTER, FORWARD)
        self.assert_drive(board)
        board.send_rc(FORWARD, FORWARD, channels_count=11)
        self.assertEqual(board.outputs(), (FULL, STOP))
        self.assert_drive(board, (FULL, STOP))
        for _ in range(3):
            board.send_rc(FORWARD, CENTER)
        self.assert_drive(board)

    def test_duplicate_sample_does_not_extend_350ms_lease(self):
        board = self.running()
        board.send_rc(FORWARD, FORWARD, boot_ms=2000)
        sample_at = board.time_us
        board.advance(200)
        board.send_rc(FORWARD, FORWARD, boot_ms=2000)
        board.advance_us(sample_at + 349000 - board.time_us)
        self.assertEqual(board.outputs(), RUNNING)
        board.advance(2)
        self.assertEqual(board.outputs(), STOPPED)

    def assert_fresh_rearm(self, board, last_stamp):
        board.send_health()
        # A repeat and only two new neutral samples must not suffice.
        for delta in (0, 1, 2):
            board.send_rc(CENTER, CENTER, boot_ms=last_stamp + delta)
        self.assert_drive(board, STOPPED, boot_ms=last_stamp + 3)
        for delta in (4, 5, 6):
            board.send_rc(CENTER, CENTER, boot_ms=last_stamp + delta)
        self.assert_drive(board, boot_ms=last_stamp + 7)

    def test_last_neutral_before_timeout_cannot_count_again(self):
        board = self.new_board()
        board.send_health()
        board.send_rc(CENTER, CENTER, boot_ms=2000)
        board.advance(351)
        self.assert_fresh_rearm(board, 2000)

    def test_uint32_wrap_advances_but_late_pre_wrap_frame_does_not(self):
        board = self.new_board()
        board.send_health()
        for stamp in (0xfffffffe, 0xffffffff, 0):
            board.send_rc(CENTER, CENTER, boot_ms=stamp)
        self.assert_drive(board, boot_ms=1)
        board.send_rc(FORWARD, FORWARD, boot_ms=0xffffffff)
        self.assertEqual(board.outputs(), STOPPED)
        self.assert_fresh_rearm(board, 1)

    def test_autopilot_restart_brakes_and_needs_fresh_health_and_neutral(self):
        board = self.running()
        board.send_rc(FORWARD, FORWARD, boot_ms=10)
        self.assertEqual(board.outputs(), STOPPED)
        self.assert_fresh_rearm(board, 10)


if __name__ == "__main__":
    unittest.main()
