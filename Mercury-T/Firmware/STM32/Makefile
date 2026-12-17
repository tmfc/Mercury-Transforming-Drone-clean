CC = arm-none-eabi-gcc
OBJCOPY = arm-none-eabi-objcopy
BUILD_DIR ?= build

CFLAGS = -mcpu=cortex-m4 -mthumb -std=gnu11 -Os -ffreestanding -fno-builtin -Wall -Wextra -Werror
LDFLAGS = -nostdlib -Tflash.ld -Wl,--gc-sections

all: $(BUILD_DIR)/track-motor.bin

l298n-meter: $(BUILD_DIR)/l298n-meter.bin

f103-button: $(BUILD_DIR)/f103-button.bin

f103-ch6-b9-ram: $(BUILD_DIR)/f103-ch6-b9-ram.bin

f103-ch12-ram: $(BUILD_DIR)/f103-ch12-ram.bin

f103-ch12-b9: $(BUILD_DIR)/f103-ch12-b9.bin

f103-dual-b8-b9: $(BUILD_DIR)/f103-dual-b8-b9.bin

f103-ch12-boot0-ram: $(BUILD_DIR)/f103-ch12-boot0-ram.bin

$(BUILD_DIR)/%.bin: $(BUILD_DIR)/%.elf
	$(OBJCOPY) -O binary $< $@

$(BUILD_DIR)/f103-ch6-b9-ram.elf $(BUILD_DIR)/f103-ch12-ram.elf $(BUILD_DIR)/f103-ch12-boot0-ram.elf: F103_FLAGS = -Wl,--defsym,IMAGE_BASE=0x20000000
$(BUILD_DIR)/f103-ch12-ram.elf: F103_FLAGS += -DF103_CH12_RAM
$(BUILD_DIR)/f103-ch6-b9-ram.elf: F103_FLAGS += -DF103_PB9_AXIS=0
$(BUILD_DIR)/f103-ch12-b9.elf $(BUILD_DIR)/f103-ch12-boot0-ram.elf: F103_FLAGS += -DF103_PB9_AXIS=1
$(BUILD_DIR)/f103-dual-b8-b9.elf: F103_FLAGS = -DF103_DUAL_INPUTS
$(BUILD_DIR)/f103-button.elf $(BUILD_DIR)/f103-ch6-b9-ram.elf $(BUILD_DIR)/f103-ch12-ram.elf $(BUILD_DIR)/f103-ch12-boot0-ram.elf $(BUILD_DIR)/f103-ch12-b9.elf $(BUILD_DIR)/f103-dual-b8-b9.elf: main.c f103_button.h motor_hw.h rc_drive.h mavlink_rx.h flash.ld Makefile
	mkdir -p $(BUILD_DIR)
	$(CC) $(filter-out -mcpu=cortex-m4,$(CFLAGS)) -mcpu=cortex-m3 -DF103_BUTTON $(F103_FLAGS) $(LDFLAGS) main.c -o $@

$(BUILD_DIR)/track-motor.elf: main.c motor_hw.h rc_drive.h mavlink_rx.h flash.ld Makefile
	mkdir -p $(BUILD_DIR)
	$(CC) $(CFLAGS) $(LDFLAGS) main.c -o $@

$(BUILD_DIR)/l298n-meter.elf: l298n_meter.c flash.ld Makefile
	mkdir -p $(BUILD_DIR)
	$(CC) $(CFLAGS) $(LDFLAGS) $< -o $@

.PHONY: all l298n-meter f103-button f103-ch6-b9-ram f103-ch12-ram f103-ch12-boot0-ram f103-ch12-b9 f103-dual-b8-b9
