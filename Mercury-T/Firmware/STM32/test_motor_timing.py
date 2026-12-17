"""Run the F407 and F103 binaries against their respective timer and GPIO layouts."""
from pathlib import Path
import unittest

from unicorn.arm_const import UC_CPU_ARM_CORTEX_M4

from test_f103_button import Board, DEFAULT_IMAGE, MAILBOX_MAGIC, MotorOutput, SRAM, TIM2


class F407Board(Board):
    model = UC_CPU_ARM_CORTEX_M4
    stack_top = 0x20020000
    ram_size = 128 * 1024
    uart = 0x40004C00  # UART4
    timer = 0x40000C00  # TIM5
    timer_mask = 0xFFFFFFFF
    gpio_base = 0x40020000
    odr, bsrr, brr = 0x14, 0x18, None

    def init_board(self):
        self.write(self.gpio_base, 0xA8000000)  # GPIOA MODER reset state, including JTDI on PA15.
        self.write(self.gpio_base + 0x400, 0x280)

    def outputs(self):
        pb = self.read(self.gpio_base + 0x400 + self.odr)
        pc = self.read(self.gpio_base + 0x800 + self.odr)
        return (
            MotorOutput(self.read(TIM2 + 0x3C), bool(pb & (1 << 11)), bool(pb & (1 << 12))),
            MotorOutput(self.read(TIM2 + 0x34), bool(pc & 1), bool(pc & 2)),
        )


def qualify(board):
    board.send_health(v2=True)
    for _ in range(3):
        board.send_rc(1499, 1499, v2=True)


class MotorTiming(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.f407 = (Path(__file__).parent / 'build/track-motor.bin').read_bytes()
        cls.images = ((Board, DEFAULT_IMAGE.read_bytes(), 8000), (F407Board, cls.f407, 16000))

    def test_f407_independent_drive_reversal_and_uart_error(self):
        board = F407Board(self.f407)
        board.advance(1110)
        qualify(board)
        board.send_rc(1065, 1267, v2=True)
        board.advance(5)
        forward = MotorOutput(0, True, False)
        half = MotorOutput(8000, True, False)
        self.assertEqual(board.outputs(), (forward, half))
        board.send_rc(1933, 1267)
        start = board.time_us
        for _ in range(4):
            board.advance(215)
            board.send_health()
            board.send_rc(1933, 1267)
            self.assertEqual(board.outputs(), (MotorOutput(16000, False, False), half))
        board.advance_us(1_050_000 - (board.time_us - start))
        self.assertEqual(board.outputs(), (MotorOutput(0, False, True), half))
        board.advance(55)
        self.assertEqual(board.outputs(), (MotorOutput(0, True, True), half))
        board.write(board.uart, 0xC8)  # ORE without a usable byte
        board.advance(1)
        self.assertEqual(board.outputs(), (MotorOutput(16000, False, True), MotorOutput(16000, False, False)))

    def test_running_reset_does_not_queue_motion_or_count_early_neutral(self):
        for model, image, period in self.images:
            with self.subTest(model=model.__name__):
                board = model(image)
                board.advance(1110)
                qualify(board)
                board.send_rc(1933, 1933)
                board.advance(105)
                self.assertEqual(board.outputs(), (MotorOutput(0, True, True),) * 2)
                board = model(image, sram=board.cpu.mem_read(SRAM, board.ram_size))
                idle = (MotorOutput(period, False, False),) * 2
                board.advance(950)
                qualify(board)
                board.send_rc(1065, 1065)
                board.advance(50)
                self.assertEqual(board.outputs(), idle)
                if model is Board:
                    self.assertEqual(board.read(MAILBOX_MAGIC), 0, 'takeover during startup must stick')
                    board.set_button(True)
                board.advance(100)
                board.send_health()
                board.send_rc(1065, 1065)
                board.advance(10)
                self.assertEqual(board.outputs(), idle)
                qualify(board)
                board.send_rc(1065, 1065)
                board.advance(5)
                self.assertEqual(board.outputs(), (MotorOutput(0, True, False),) * 2)

    def test_last_pwm_change_must_settle_before_enabling(self):
        for model, image, period in self.images:
            with self.subTest(model=model.__name__):
                board = model(image)
                board.advance(1110)
                qualify(board)
                start = board.time_us
                board.send_rc(1933, 1933)
                frame_time = board.time_us - start
                board.advance_us(99_800 - frame_time)
                board.send_rc(1731, 1933)  # only CH6 changes, 200 us before DIR settles
                board.advance(1)
                self.assertEqual(board.outputs(), (MotorOutput(period // 2, False, True), MotorOutput(0, True, True)))
                board.advance(3)
                self.assertEqual(board.outputs(), (MotorOutput(period // 2, True, True), MotorOutput(0, True, True)))


if __name__ == '__main__':
    unittest.main()
