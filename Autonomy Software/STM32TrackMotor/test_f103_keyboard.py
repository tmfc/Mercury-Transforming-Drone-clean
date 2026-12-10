import struct
import unittest

from f103_keyboard import Deadman, Mailbox


class MemoryLink:
    def __init__(self, magic=0x364B5442, command=0):
        self.magic = magic
        self.command = struct.pack("<I", command)
        self.operations = []

    def read_mem32(self, address, size, apsel, csw):
        self.operations.append(("read", address, size, apsel, csw))
        return list(struct.pack("<I", self.magic) + self.command)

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
        read = ("read", 0x20004FF8, 8, 0, 0)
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
        self.assertEqual(link.command, b"\x03\x00\x00\x00")
        self.assertEqual(link.operations[-1][0], "read")

    def test_ch12_sender_does_not_drive_ch6_after_board_reset(self):
        link = MemoryLink(magic=0x434b5442)
        mailbox = Mailbox(link)
        mailbox.magic = link.magic
        mailbox.send(lambda: False)
        link.magic = 0x364b5442
        link.command = bytes(4)
        with self.assertRaises(RuntimeError):
            mailbox.send(lambda: True)
        self.assertEqual(link.command, bytes(4))

    def test_reboot_detected_even_when_magic_is_already_republished(self):
        link = MemoryLink(command=0xFFFFFFFF)
        mailbox = Mailbox(link)
        mailbox.send(lambda: False)
        self.assertEqual(link.command, b"\x02\x00\x00\x00")  # Not the zero boot marker.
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
        self.assertTrue(self.sample(0.08, down=True))

    def test_held_key_at_start_does_not_enable_until_neutral_interval(self):
        for now in (0.00, 0.02, 0.04, 0.06):
            self.assertFalse(self.sample(now, down=True))
        self.assertFalse(self.sample(0.08))
        self.assertFalse(self.sample(0.10))
        self.assertFalse(self.sample(0.12, down=True))  # Press before 50 ms.
        for now in (0.14, 0.16, 0.18, 0.20):
            self.assertFalse(self.sample(now))
        self.assertTrue(self.sample(0.22, down=True))
        self.assertTrue(self.sample(0.24, down=True))
        self.assertFalse(self.sample(0.26))

    def test_focus_loss_while_held_requires_release_even_after_refocus(self):
        self.arm()
        self.assertFalse(self.sample(0.10, focused=False, down=True))
        self.assertFalse(self.sample(0.12, down=True))
        self.assertFalse(self.sample(0.14, down=True))
        for now in (0.16, 0.18, 0.20, 0.22):
            self.assertFalse(self.sample(now))
        self.assertTrue(self.sample(0.24, down=True))

    def test_stalled_sender_never_resumes_a_stale_press(self):
        self.arm()
        self.assertFalse(self.sample(0.35, down=True))
        self.assertFalse(self.sample(0.37, down=True))
        for now in (0.39, 0.41, 0.43, 0.45):
            self.assertFalse(self.sample(now))
        self.assertTrue(self.sample(0.47, down=True))

    def test_neutral_interval_starts_after_completed_write(self):
        self.assertFalse(self.gate.sample(0.00, True, False))
        self.gate.sent(0.03)
        self.assertFalse(self.sample(0.04))
        self.assertFalse(self.sample(0.06))
        self.assertFalse(self.sample(0.07, down=True))


if __name__ == "__main__":
    unittest.main()
