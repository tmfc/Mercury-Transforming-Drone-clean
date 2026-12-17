#include "motor_hw.h"

/* STM32F103C8T6 bench target. Uses the reset clock (8 MHz HSI); SWD stays enabled. */
#define GPIOA UINT32_C(0x40010800)
#define GPIOB UINT32_C(0x40010c00)
#define GPIO_BSRR 0x10
#define RECEIVE_UART UINT32_C(0x40013800) /* USART1 */
#define TIM3 UINT32_C(0x40000400)
#define RCC UINT32_C(0x40021000)
#define AFIO UINT32_C(0x40010000)
#define PWM_COUNTS 8000u
#define STACK_TOP UINT32_C(0x20004ff0) /* 8-byte aligned below the SWD mailbox. */
#define KEY_BOOT REG(STACK_TOP, 4)  /* Firmware only; retained across MCU resets. */
#define KEY_MAGIC REG(STACK_TOP, 8)
#define KEY_WORD REG(STACK_TOP, 12) /* Boot generation : sequence : pressed (24:7:1). */
#if defined(F103_DUAL_INPUTS)
#define BUTTON_FIRST_PIN 8u
enum { BUTTON_AXIS = 0, BUTTON_COUNT = 2, BUTTON_MAGIC = 0x38425444 }; /* PB8: CH6; PB9: CH12. */
#elif defined(F103_PB9_AXIS)
#define BUTTON_FIRST_PIN 9u
enum { BUTTON_AXIS = F103_PB9_AXIS, BUTTON_COUNT = 1, BUTTON_MAGIC = BUTTON_AXIS == 0 ? 0x36423942 : 0x394b5442 };
_Static_assert(F103_PB9_AXIS < RC_DRIVE_COUNT && F103_PB9_AXIS >= 0, "invalid PB9 axis");
#elif defined(F103_CH12_RAM)
enum { BUTTON_AXIS = 1, BUTTON_COUNT = 1, BUTTON_MAGIC = 0x434b3242 }; /* Distinct mailbox; reset must not drive CH6. */
#else
enum { BUTTON_AXIS = 0, BUTTON_COUNT = 1, BUTTON_MAGIC = 0x364b3242 };
#endif

static const MotorPins motor_pins[RC_DRIVE_COUNT] = {
    {GPIOB, BIT(11), BIT(12), TIM_CCR3}, /* CH6: PB10 / PB11 / PB12 */
    {GPIOB, BIT(0), BIT(1), TIM_CCR1},   /* CH12: PA0 / PB0 / PB1 */
};

static void f1_pin(uint32_t gpio, unsigned pin, unsigned mode) {
    const unsigned offset = pin < 8 ? 0 : 4; /* CRL / CRH, four bits per pin */
    const unsigned shift = 4 * (pin % 8);
    REG(gpio, offset) = (REG(gpio, offset) & ~(15u << shift)) | (mode << shift);
}

static void init_hardware(void) {
    KEY_MAGIC = 0;
    KEY_WORD = 0;
    const uint32_t boot = (KEY_BOOT + 1u) & 0xffffffu;
    KEY_BOOT = boot ? boot : 1u; /* Zero never authorizes a cleared command. */
    REG(RCC, 0x18) |= BIT(0) | BIT(2) | BIT(3) | BIT(14); /* AFIO, GPIOA/B, USART1 */
    REG(RCC, 0x1c) |= BIT(0) | BIT(1); /* TIM2 / TIM3 */
    (void)REG(RCC, 0x1c);
    REG(GPIOB, GPIO_BSRR) = (BIT(11) | BIT(12) | BIT(0) | BIT(1)) << 16;
    f1_pin(GPIOB, 11, 2); f1_pin(GPIOB, 12, 2); /* 2 MHz push-pull */
    f1_pin(GPIOB, 0, 2);  f1_pin(GPIOB, 1, 2);

    REG(AFIO, 0x04) = 2u << 8; /* TIM2 partial remap 2: CH1 PA0, CH3 PB10. */
    REG(TIM2, TIM_ARR) = PWM_COUNTS - 1;
    REG(TIM2, TIM_CCMR1) = REG(TIM2, TIM_CCMR2) = (6u << 4) | BIT(3);
    REG(TIM2, TIM_CCR1) = REG(TIM2, TIM_CCR3) = PWM_COUNTS;
    REG(TIM2, TIM_EGR) = BIT(0);
    REG(TIM2, TIM_CCER) = BIT(0) | BIT(8);
    REG(TIM2, TIM_CR1) = BIT(0);
    f1_pin(GPIOA, 0, 10); f1_pin(GPIOB, 10, 10); /* 2 MHz alternate push-pull */

    REG(GPIOA, GPIO_BSRR) = BIT(10); /* UART RX idles high. */
    f1_pin(GPIOA, 10, 8);
#ifdef BUTTON_FIRST_PIN
    for (unsigned pin = BUTTON_FIRST_PIN; pin < BUTTON_FIRST_PIN + BUTTON_COUNT; ++pin) {
        REG(GPIOB, GPIO_BSRR) = BIT(pin) << 16;
        f1_pin(GPIOB, pin, 8); /* Input pull-down; an open jumper is released. */
    }
#else
    REG(GPIOA, GPIO_BSRR) = BIT(8);
    f1_pin(GPIOA, 8, 8);
#endif
    REG(RECEIVE_UART, UART_BRR) = (8000000u + UART_BAUD / 2u) / UART_BAUD;
    REG(RECEIVE_UART, UART_CR1) = BIT(13) | BIT(2);
    REG(TIM3, TIM_PSC) = 7;
    REG(TIM3, TIM_ARR) = UINT16_MAX;
    REG(TIM3, TIM_EGR) = BIT(0);
    REG(TIM3, TIM_CR1) = BIT(0);
    KEY_MAGIC = BUTTON_MAGIC;
}

/* The foreground loop polls much faster than TIM3's 65.536 ms wrap. */
static uint32_t clock_us(uint32_t previous) {
    return previous + (uint16_t)(REG(TIM3, TIM_CNT) - previous);
}

enum { BUTTON_STABLE_US = 20000 };
enum HostKey { HOST_DISARMED, HOST_RELEASED, HOST_PENDING, HOST_HELD };

/* All local inputs share the press/release and alternating-direction state machine. */
typedef struct {
    uint32_t edge_at;
    int8_t demand;
    bool down, armed, next_reverse;
#ifndef BUTTON_FIRST_PIN
    uint32_t last_word, last_update, host_pressed_at;
    enum HostKey host;
#endif
} BenchButton;

#ifndef BUTTON_FIRST_PIN
static enum HostKey keyboard_step(BenchButton *key, uint32_t now) {
    const uint32_t word = KEY_WORD;
    const bool current = (word >> 8) == KEY_BOOT;
    if (!current || now - key->last_update >= 250000u) key->host = HOST_DISARMED;
    if (!current || word == key->last_word) return key->host;

    key->last_word = word;
    key->last_update = now;
    if (!(word & 1u)) {
        key->host = HOST_RELEASED; /* A fresh release is mandatory after boot or host loss. */
    } else if (key->host == HOST_RELEASED) {
        key->host = HOST_PENDING;
        key->host_pressed_at = now;
    } else if (key->host == HOST_PENDING && now - key->host_pressed_at >= BUTTON_STABLE_US) {
        key->host = HOST_HELD; /* Only a different pressed heartbeat can confirm the hold. */
    }
    return key->host;
}
#endif

static int button_step(BenchButton keys[BUTTON_COUNT], unsigned axis, uint32_t now) {
    const unsigned index = axis - BUTTON_AXIS;
    if (index >= BUTTON_COUNT) return 0;
    BenchButton *key = &keys[index];
#ifdef BUTTON_FIRST_PIN
    const enum HostKey host = HOST_DISARMED;
    const bool down = (REG(GPIOB, 0x08) & BIT(BUTTON_FIRST_PIN + index)) != 0;
#else
    const enum HostKey host = keyboard_step(key, now);
    const bool down = !(REG(GPIOA, 0x08) & BIT(8)) || host == HOST_HELD;
#endif
    if (down != key->down) { key->edge_at = now; key->down = down; }
    const bool stable = now - key->edge_at >= BUTTON_STABLE_US;
    if (!down) {
        key->demand = 0; /* Do not debounce the stop. */
        if (stable && host != HOST_PENDING) key->armed = true;
    } else if (key->armed && (stable || host == HOST_HELD)) {
        key->armed = false;
        key->demand = key->next_reverse ? -25 : 25;
        key->next_reverse = !key->next_reverse;
    }
    return key->demand;
}
