# MW-01 · 配送与远程操控软件

本目录用于轮式无人机的配送作业与远程操控。对应的 [ESP32-S3 执行板固件](../Firmware/ActuationBoard/) 单独存放。

- 安装、虚拟环境及运行入口见[MW-01 说明](../README.md#软件安装与运行)。
- [遥控前端开发说明](TeleopFrontendDev/README.md)介绍开发、构建和测试脚本。
- [执行控制板串口协议](ExperimentDev/SerialTests/README.md)说明树莓派与 ESP32-S3 之间的二进制通信。
- [MAVLink 命令参考](mavlink_command.txt)、[ArduPilot 配平记录](ardupilot_trim.txt)及[硬件连接示意图](schematics.drawio)保留原参数，补充中文说明。

原图中的电源、电机和电池规格未在本次翻译中重新验证，不应将原理示意图直接作为最终接线或采购依据。
