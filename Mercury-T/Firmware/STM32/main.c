#include "motor_hw.h"
#include "mavlink_rx.h"

enum {
    PWM_SETTLE_US = 3000,
    DIRECTION_SETTLE_US = 100000,
    REVERSAL_BRAKE_US = 1000000, /* Unloaded bench interval; no shaft-speed feedback. */
    STARTUP_INHIBIT_US = REVERSAL_BRAKE_US + DIRECTION_SETTLE_US,
};

#ifdef F103_BUTTON
#include "f103_button.h"
#else
#define STACK_TOP UINT32_C(0x20020000)
#define RCC   UINT32_C(0x40023800)
#define GPIOA UINT32_C(0x40020000)
#define GPIOB UINT32_C(0x40020400)
#define GPIOC UINT32_C(0x40020800)
#define TIM5  UINT32_C(0x40000c00)
#define RECEIVE_UART UINT32_C(0x40004c00)

enum {
    GPIO_MODER = 0x00, GPIO_PUPDR = 0x0c, GPIO_BSRR = 0x18,
    GPIO_AFRL = 0x20, GPIO_AFRH = 0x24,
    UART_RX_PIN = 1,
    MOTOR1_PWM = 10, MOTOR1_BRK = 11, MOTOR1_DIR = 12, /* PB10/PB11/PB12 */
    MOTOR2_PWM = 15, MOTOR2_BRK = 0, MOTOR2_DIR = 1,   /* PA15/PC0/PC1 */
    PWM_COUNTS = 16000,
};

/* Order matches the RC calibration table: CH6, then CH12. */
static const MotorPins motor_pins[RC_DRIVE_COUNT] = {
    {GPIOB, BIT(MOTOR1_BRK), BIT(MOTOR1_DIR), TIM_CCR3},
    {GPIOC, BIT(MOTOR2_BRK), BIT(MOTOR2_DIR), TIM_CCR1},
};
#endif

typedef struct {
    uint32_t pwm_started_us, direction_at_us, braked_at_us;
    int8_t applied;
    enum { STOPPED, PWM_SETTLING, RUNNING } phase;
    bool reverse, direction_settling, reversal_wait;
} Motor;

#ifndef F103_BUTTON
static void gpio_mode(uint32_t port, unsigned pin, unsigned mode) {
    const unsigned shift = 2u * pin;
    REG(port, GPIO_MODER) = (REG(port, GPIO_MODER) & ~(3u << shift)) | (mode << shift);
}
#endif

static uint32_t clock_us(uint32_t previous);

static void motor_stop(const MotorPins *pins) {
    REG(pins->gpio, GPIO_BSRR) = pins->brk << 16;
    REG(TIM2, pins->ccr) = PWM_COUNTS; /* Idle high at the next PWM cycle. */
}

static void motor_pwm_set(const MotorPins *pins, Motor *motor, int demand) {
    const unsigned magnitude = (unsigned)(demand < 0 ? -demand : demand);
    /* PWM is active-low; only magnitude changes the compare value. */
    REG(TIM2, pins->ccr) = (100u - magnitude) * (PWM_COUNTS / 100u);
    motor->applied = (int8_t)demand;
}

static void motor_step(const MotorPins *pins, Motor *motor, int demand, uint32_t now_us) {
    if (motor->reversal_wait && now_us - motor->braked_at_us >= REVERSAL_BRAKE_US) motor->reversal_wait = false;
    if (motor->direction_settling && now_us - motor->direction_at_us >= DIRECTION_SETTLE_US) motor->direction_settling = false;

    const bool reverse = demand < 0;
    if (motor->phase != STOPPED && (demand == 0 || reverse != motor->reverse)) {
        motor_stop(pins);
        if (motor->phase == RUNNING) {
            motor->braked_at_us = clock_us(now_us);
            motor->reversal_wait = true;
        }
        motor->phase = STOPPED;
    }
    if (demand == 0) return;

    if (motor->phase == STOPPED) {
        if (reverse != motor->reverse && motor->reversal_wait) return;
        if (reverse != motor->reverse) {
            motor->reverse = reverse;
            REG(pins->gpio, GPIO_BSRR) = reverse ? pins->dir : pins->dir << 16;
            motor->direction_at_us = clock_us(now_us);
            motor->direction_settling = true;
        }
        motor_pwm_set(pins, motor, demand);
        motor->pwm_started_us = clock_us(now_us);
        motor->phase = PWM_SETTLING;
    } else {
        if (demand != motor->applied) {
            motor_pwm_set(pins, motor, demand);
            /* The new compare takes effect on the next timer update, not on write. */
            if (motor->phase == PWM_SETTLING) motor->pwm_started_us = clock_us(now_us);
        }
        if (motor->phase == PWM_SETTLING && !motor->direction_settling &&
            now_us - motor->pwm_started_us >= PWM_SETTLE_US) {
            REG(pins->gpio, GPIO_BSRR) = pins->brk;
            motor->phase = RUNNING;
        }
    }
}

#ifndef F103_BUTTON
static void init_hardware(void) {
    /* Hardware reset selects 16 MHz HSI and undivided AHB/APB1. */
    REG(RCC, 0x30) |= BIT(0) | BIT(1) | BIT(2); /* GPIOA, GPIOB, GPIOC */
    (void)REG(RCC, 0x30);
    REG(GPIOB, GPIO_BSRR) = (BIT(MOTOR1_BRK) | BIT(MOTOR1_DIR)) << 16;
    REG(GPIOC, GPIO_BSRR) = (BIT(MOTOR2_BRK) | BIT(MOTOR2_DIR)) << 16;
    gpio_mode(GPIOB, MOTOR1_BRK, 1);
    gpio_mode(GPIOB, MOTOR1_DIR, 1);
    gpio_mode(GPIOC, MOTOR2_BRK, 1);
    gpio_mode(GPIOC, MOTOR2_DIR, 1);

    REG(RCC, 0x40) |= BIT(0) | BIT(3) | BIT(19); /* TIM2, TIM5, UART4 */
    (void)REG(RCC, 0x40);
    REG(TIM2, TIM_ARR) = PWM_COUNTS - 1;
    REG(TIM2, TIM_CCMR1) = (6u << 4) | BIT(3); /* PWM mode 1 with compare preload. */
    REG(TIM2, TIM_CCMR2) = (6u << 4) | BIT(3);
    REG(TIM2, TIM_CCR1) = PWM_COUNTS;
    REG(TIM2, TIM_CCR3) = PWM_COUNTS;
    REG(TIM2, TIM_EGR) = BIT(0);
    REG(TIM2, TIM_CCER) = BIT(0) | BIT(8);
    REG(TIM2, TIM_CR1) = BIT(0); /* Shared free-running PWM; neither motor resets the timer. */
    REG(GPIOB, GPIO_AFRH) |= 1u << (4u * (MOTOR1_PWM - 8)); /* PB10 AF1, TIM2_CH3. */
    REG(GPIOA, GPIO_AFRH) |= 1u << (4u * (MOTOR2_PWM - 8)); /* PA15 AF1, TIM2_CH1. */
    gpio_mode(GPIOB, MOTOR1_PWM, 2);
    gpio_mode(GPIOA, MOTOR2_PWM, 2);

    REG(GPIOA, GPIO_PUPDR) |= 1u << (2u * UART_RX_PIN); /* UART idle is high. */
    REG(GPIOA, GPIO_AFRL) |= 8u << (4u * UART_RX_PIN); /* PA1 AF8: UART4_RX. */
    gpio_mode(GPIOA, UART_RX_PIN, 2);
    REG(RECEIVE_UART, UART_BRR) = (16000000u + UART_BAUD / 2u) / UART_BAUD;
    REG(RECEIVE_UART, UART_CR1) = BIT(13) | BIT(2); /* UART enabled, receive only, 8N1. */
    REG(TIM5, TIM_PSC) = 16 - 1; /* Free-running 32-bit timer, 1 us per count. */
    REG(TIM5, TIM_ARR) = UINT32_MAX;
    REG(TIM5, TIM_EGR) = BIT(0);
    REG(TIM5, TIM_CR1) = BIT(0);
}

static uint32_t clock_us(uint32_t previous) {
    (void)previous;
    return REG(TIM5, TIM_CNT);
}
#endif

_Noreturn static void fault(void) {
    for (unsigned i = 0; i < RC_DRIVE_COUNT; ++i) motor_stop(&motor_pins[i]);
#ifdef F103_BUTTON
    KEY_MAGIC = 0;
#endif
    for (;;) {}
}

_Noreturn void reset(void) {
    init_hardware();
    RcDrive rc;
    rc.have_timestamp = false;
    rc_drive_lost(&rc);
    bool startup = true; /* After reset the previous shaft direction is unknown. */
    MavlinkRx rx;
    mavlink_rx_reset(&rx);
    uint32_t last_byte_us = 0;
    uint32_t now_us = 0;
#ifdef F103_BUTTON
    BenchButton keys[BUTTON_COUNT];
    for (unsigned i = 0; i < BUTTON_COUNT; ++i)
        keys[i] = (BenchButton){.edge_at = STARTUP_INHIBIT_US};
    bool local_button = true;
#endif
    Motor motors[RC_DRIVE_COUNT];
    for (unsigned i = 0; i < RC_DRIVE_COUNT; ++i) {
        motors[i].phase = STOPPED;
        motors[i].reverse = false;
        motors[i].direction_settling = false;
        motors[i].reversal_wait = false;
    }
    for (;;) {
        now_us = clock_us(now_us);
        if (startup && now_us >= STARTUP_INHIBIT_US) startup = false;
        rc_drive_expire(&rc, now_us);
        const uint32_t status = REG(RECEIVE_UART, UART_SR);
        if (status & (UART_RXNE | UART_ERROR)) {
            const uint8_t byte = (uint8_t)REG(RECEIVE_UART, UART_DR); /* SR then DR clears errors. */
            if (status & UART_ERROR) {
                mavlink_rx_reset(&rx);
                rc_drive_lost(&rc);
            } else {
                if (now_us - last_byte_us >= UART_FRAME_GAP_US) mavlink_rx_reset(&rx);
                last_byte_us = now_us;
                const enum MavlinkMessage message = mavlink_rx_feed(&rx, byte);
#ifdef F103_BUTTON
                if (local_button && message != MAV_NONE) {
                    local_button = false; /* Never fall back to a held button on link loss. */
                    KEY_MAGIC = 0;
                }
#endif
                /* Takeover is permanent even during the hold, but never queue a start. */
                if (startup) continue;
                switch (message) {
                case MAV_SYS_STATUS:
                    rc_drive_health(&rc, rx.payload, rx.header[0], now_us);
                    break;
                case MAV_RC_CHANNELS:
                    rc_drive_sample(&rc, rx.payload, rx.header[0], now_us);
                    break;
                case MAV_NONE:
                    break;
                }
            }
        }
        if (startup) continue;
        for (unsigned i = 0; i < RC_DRIVE_COUNT; ++i) {
            int demand = rc.axis[i].demand;
#ifdef F103_BUTTON
            if (local_button) demand = button_step(keys, i, now_us);
#endif
            motor_step(&motor_pins[i], &motors[i], demand, now_us);
        }
    }
}

__attribute__((section(".vectors"), used))
static const uintptr_t vectors[16] = {
    STACK_TOP, (uintptr_t)reset,
    [2 ... 15] = (uintptr_t)fault,
};
