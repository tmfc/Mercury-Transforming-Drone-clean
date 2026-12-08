CC = arm-none-eabi-gcc
OBJCOPY = arm-none-eabi-objcopy
BUILD_DIR ?= build

CFLAGS = -mcpu=cortex-m4 -mthumb -std=gnu11 -Os -ffreestanding -fno-builtin -Wall -Wextra -Werror
LDFLAGS = -nostdlib -Tflash.ld -Wl,--gc-sections

all: $(BUILD_DIR)/track-motor.bin

l298n-meter: $(BUILD_DIR)/l298n-meter.bin

$(BUILD_DIR)/%.bin: $(BUILD_DIR)/%.elf
	$(OBJCOPY) -O binary $< $@

$(BUILD_DIR)/track-motor.elf: main.c rc_drive.h mavlink_rx.h flash.ld Makefile
	mkdir -p $(BUILD_DIR)
	$(CC) $(CFLAGS) $(LDFLAGS) main.c -o $@

$(BUILD_DIR)/l298n-meter.elf: l298n_meter.c flash.ld Makefile
	mkdir -p $(BUILD_DIR)
	$(CC) $(CFLAGS) $(LDFLAGS) $< -o $@

.PHONY: all l298n-meter
