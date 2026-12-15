import struct
import unittest

from f103_keyboard import CH12_MAGIC, MAGIC, Deadman, Mailbox


class MemoryLink:
    def __init__(self, magic=MAGIC, command=0, boot=0x123456):
        self.boot = boot
        self.magic = magic
        self.command = struct.pack("<I", command)
        self.operations = []

    def read_mem32(self, address, size, apsel, csw):
        self.operations.append(("read", address, size, apsel, csw))
        return list(struct.pack("<II", self.boot, self.magic) + self.command)

    def write_mem32(self, address, data, apsel, csw):
        self.operations.append(("write", address, data, apsel, csw))
        self.command = data


class MailboxTests(unittest.TestCase):
    def test_single_little_endian_command_with_a_new_sequence_each_time(self):
        # The previous sender died with a press in the mailbox.
        link = MemoryLink(command=0x12345679)
        mailbox = Mailbox(link)
        mailbox.send(lambda: False)
        mailbox.send(lambda: True)
        mailbox.send(lambda: True)
        mailbox.send(lambda: False)
        read = ("read", 0x20004FF4, 12, 0, 0)
        self.assertEqual(link.operations, [
            read, ("write", 0x20004FFC, b"\x7a\x56\x34\x12", 0, 0),
            read, ("write", 0x20004FFC, b"\x7d\x56\x34\x12", 0, 0),
            read, ("write", 0x20004FFC, b"\x7f\x56\x34\x12", 0, 0),
            read, ("write", 0x20004FFC, b"\x80\x56\x34\x12", 0, 0),
        ])

    def test_rc_takeover_prevents_even_shutdown_write(self):
        link = MemoryLink()
        mailbox = Mailbox(link)
        mailbox.send(lambda: True)
        link.magic = 0
        with self.assertRaises(RuntimeError):
            mailbox.send(lambda: False)
        self.assertEqual(link.command, b"\x03\x56\x34\x12")
        self.assertEqual(link.operations[-1][0], "read")

    def test_legacy_mailboxes_are_never_written(self):
        for old, new in ((0x364B5442, MAGIC), (0x434B5442, CH12_MAGIC)):
            with self.subTest(magic=old):
                link = MemoryLink(magic=old)
                mailbox = Mailbox(link)
                mailbox.magic = new
                with self.assertRaises(RuntimeError):
                    mailbox.send(lambda: True)
                self.assertEqual(link.command, bytes(4))

    def test_ch12_sender_does_not_drive_ch6_after_board_reset(self):
        link = MemoryLink(magic=CH12_MAGIC)
        mailbox = Mailbox(link)
        mailbox.magic = CH12_MAGIC
        mailbox.send(lambda: False)
        previous = link.command
        link.magic = MAGIC  # A late neutral write may have preserved the previous word.
        with self.assertRaises(RuntimeError):
            mailbox.send(lambda: True)
        self.assertEqual(link.command, previous)

    def test_sequence_wrap_preserves_boot_and_external_writes_are_detected(self):
        link = MemoryLink(command=0xFFFFFFFF, boot=0xFFFFFF)
        mailbox = Mailbox(link)
        mailbox.send(lambda: False)
        self.assertEqual(link.command, b"\x00\xff\xff\xff")
        link.command = b"\x00" * 4
        with self.assertRaisesRegex(RuntimeError, "target restarted"):
            mailbox.send(lambda: True)
        self.assertEqual(link.command, b"\x00" * 4)


class DeadmanTests(unittest.TestCase):
    def setUp(self):
        self.gate = Deadman()

    def sample(self, now, focused=True, down=False):
        pressed = self.gate.sample(now, focused, down)
        self.gate.sent(now)
        return pressed

    def arm(self):
        for now in (0.00, 0.02, 0.04, 0.06):
            self.assertFalse(self.sample(now))
        self.assertFalse(self.sample(0.08, down=True))
        self.assertTrue(self.sample(0.10, down=True))

    def test_release_cancels_pending_press_and_stops_a_confirmed_hold_immediately(self):
        self.arm()
        self.assertFalse(self.sample(0.101))
        self.assertFalse(self.sample(0.110, down=True))
        self.assertFalse(self.sample(0.129, down=True))
        self.assertFalse(self.sample(0.130))
        self.assertFalse(self.sample(0.131, down=True))
        self.assertFalse(self.sample(0.150, down=True))
        self.assertTrue(self.sample(0.152, down=True))

    def test_held_key_at_start_does_not_enable_until_neutral_interval(self):
        for now in (0.00, 0.02, 0.04, 0.06):
            self.assertFalse(self.sample(now, down=True))
        self.assertFalse(self.sample(0.08))
        self.assertFalse(self.sample(0.10))
        self.assertFalse(self.sample(0.12, down=True))  # Press before 50 ms.
        self.assertFalse(self.sample(0.15, down=True))
        for now in (0.16, 0.18, 0.20, 0.22):
            self.assertFalse(self.sample(now))
        self.assertFalse(self.sample(0.24, down=True))
        self.assertTrue(self.sample(0.26, down=True))
        self.assertFalse(self.sample(0.27))

    def test_focus_loss_while_held_requires_release_even_after_refocus(self):
        self.arm()
        self.assertFalse(self.sample(0.12, focused=False, down=True))
        self.assertFalse(self.sample(0.14, down=True))
        self.assertFalse(self.sample(0.17, down=True))
        for now in (0.18, 0.20, 0.22, 0.24):
            self.assertFalse(self.sample(now))
        self.assertFalse(self.sample(0.26, down=True))
        self.assertTrue(self.sample(0.29, down=True))

    def test_stalled_sender_never_resumes_a_stale_press(self):
        self.arm()
        self.assertFalse(self.sample(0.35, down=True))
        self.assertFalse(self.sample(0.38, down=True))
        for now in (0.39, 0.41, 0.43, 0.45):
            self.assertFalse(self.sample(now))
        self.assertFalse(self.sample(0.47, down=True))
        self.assertTrue(self.sample(0.50, down=True))

    def test_neutral_interval_starts_after_completed_write(self):
        self.assertFalse(self.gate.sample(0.00, True, False))
        self.gate.sent(0.03)
        self.assertFalse(self.sample(0.04))
        self.assertFalse(self.sample(0.06))
        self.assertFalse(self.sample(0.07, down=True))
        self.assertFalse(self.sample(0.10, down=True))


if __name__ == "__main__":
    unittest.main()
