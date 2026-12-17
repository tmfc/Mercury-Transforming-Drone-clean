#include <stdbool.h>
#include <stdint.h>

/* M144Z-M4: KEY_UP is active high on PA0. Test L298N A only. */
#define REG(address) (*(volatile uint32_t *)(address))
#define RCC_AHB1ENR REG(0x40023830u)
#define GPIOA_PUPDR REG(0x4002000cu)
#define GPIOA_IDR   REG(0x40020010u)
#define GPIOF_MODER REG(0x40021400u)
#define GPIOF_BSRR  REG(0x40021418u)
#define SYST_CTRL   REG(0xe000e010u)
#define SYST_LOAD   REG(0xe000e014u)
#define SYST_VAL    REG(0xe000e018u)

enum { ENA = 1u << 6, IN1 = 1u << 7, IN2 = 1u << 8, DEBOUNCE_MS = 30, MAX_ON_MS = 10000 };

static bool key_down(void) {
    return (GPIOA_IDR & 1u) != 0;
}

static void tick(void) {
    while (!(SYST_CTRL & (1u << 16))) {} /* Reading clears COUNTFLAG. */
}

static void wait_key(bool pressed) {
    unsigned stable = 0;
    while (stable < DEBOUNCE_MS) {
        tick();
        stable = key_down() == pressed ? stable + 1 : 0;
    }
}

_Noreturn static void fault(void) {
    GPIOF_BSRR = ENA << 16;
    for (;;) {}
}

_Noreturn void reset(void) {
    RCC_AHB1ENR |= (1u << 5) | 1u; /* GPIOF, GPIOA */
    (void)RCC_AHB1ENR;
    GPIOF_BSRR = (ENA | IN1 | IN2) << 16;
    GPIOF_MODER = (GPIOF_MODER & ~(0x3fu << 12)) | (0x15u << 12);
    GPIOA_PUPDR = (GPIOA_PUPDR & ~3u) | 2u; /* Pull down PA0 when released. */
    SYST_LOAD = 16000u - 1; /* Reset HSI = 16 MHz; 1 ms, polling only. */
    SYST_VAL = 0;
    SYST_CTRL = 5;

    bool positive = true;
    for (;;) {
        wait_key(false); /* Also requires release after reset or timeout. */
        wait_key(true);
        GPIOF_BSRR = positive ? IN1 | (IN2 << 16) : IN2 | (IN1 << 16);
        GPIOF_BSRR = ENA;
        for (unsigned ms = 0; ms < MAX_ON_MS && key_down(); ++ms) tick();
        GPIOF_BSRR = ENA << 16;
        GPIOF_BSRR = (IN1 | IN2) << 16;
        positive = !positive;
    }
}

__attribute__((section(".vectors"), used))
static const uintptr_t vectors[16] = {
    0x20020000u, (uintptr_t)reset,
    [2 ... 15] = (uintptr_t)fault,
};
