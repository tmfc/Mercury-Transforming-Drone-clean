# Mercury 无人机系列

先按机型选目录。**无碳板承力电子舱属于 MW-01；履带、三栖上盖和水面推进方案属于 MT-01。**

| 机型 | 结构与物料 | 控制与软件 |
| --- | --- | --- |
| [MW-01 · Mercury-W 轮式陆空两栖](Mercury-W/README.md) | [原版打印件](Mercury-W/STL/) · [无碳板承力电子舱](Mercury-W/README.md#无碳板承力电子舱本地改型) · [原版 BOM](Mercury-W/BOM/Mercury%20BOM.csv) | [ESP32-S3 固件](Mercury-W/Firmware/ActuationBoard/) · [ArduPilot 与树莓派软件](Mercury-W/Software/README.md) |
| [MT-01 · Mercury-T 履带式水陆空三栖](Mercury-T/README.md) | [三栖壳体](Mercury-T/CAD/Hull/) · [水面推进制图规范](Mercury-T/Docs/DESIGN.md) | [PX4 与 STM32 履带控制](Mercury-T/Firmware/STM32/README.md) · [F103 接线](Mercury-T/Firmware/STM32/F103.md) |

两款机型分别维护图纸、物料清单、固件和验证记录。不要把一款机型的尺寸、接线、控制参数或测试结果当作另一款的依据。通用资料放在 [Shared/Datasheets](Shared/Datasheets/)，包括 [L298N 电机驱动模块程序书](Shared/Datasheets/L298N_电机驱动模块_程序书.doc)。

[上游项目与贡献者](Mercury-W/README.md#原项目核心贡献者与维护者) · [CERN-OHL-S v2 英文原文](LICENSE.md) · [非官方中文译文](LICENSE.zh-CN.md)
