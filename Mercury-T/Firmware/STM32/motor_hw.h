#ifndef MOTOR_HW_H
#define MOTOR_HW_H
#include "rc_drive.h"

#define REG(base, offset) (*(volatile uint32_t *)((base) + (offset)))
#define BIT(n) (UINT32_C(1) << (n))
#define TIM2 UINT32_C(0x40000000)
enum {
    TIM_CR1 = 0x00, TIM_EGR = 0x14, TIM_CCMR1 = 0x18, TIM_CCMR2 = 0x1c, TIM_CCER = 0x20,
    TIM_CNT = 0x24, TIM_PSC = 0x28, TIM_ARR = 0x2c, TIM_CCR1 = 0x34, TIM_CCR3 = 0x3c,
    UART_SR = 0x00, UART_DR = 0x04, UART_BRR = 0x08, UART_CR1 = 0x0c,
    UART_RXNE = BIT(5), UART_ERROR = 0x0f, UART_BAUD = 115200, UART_FRAME_GAP_US = 5000,
};

typedef struct {
    uint32_t gpio, brk, dir;
    unsigned ccr;
} MotorPins;
#endif
