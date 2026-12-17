# MT-01 · Mercury-T 履带式水陆空三栖无人机

[返回机型索引](../README.md) · [MW-01 轮式无人机](../Mercury-W/README.md)

MT-01 使用独立的三栖壳体设计和 PX4 → STM32 履带控制方案。**MW-01 的无碳板承力电子舱不属于本机型**，其包络、肩座间距和验证报告不能用于本机的装配或浮力计算。

## 机身与水面推进

- [上盖 STEP（2.5 mm 空壳）](CAD/Hull/三栖上半_2.5mm空壳上盖.step) · [上盖交互预览](CAD/Hull/上盖预览.html)（下载后用浏览器打开） · [上下壳合盖面叠图](CAD/Hull/三栖上下壳_合盖面叠图.png)
- [水面推进工程图设计规范](Docs/DESIGN.md)：用于方案与试验图，不代表推进器已定型，也不代表整机已通过水密、稳性或飞行验证。

## 履带控制

- [STM32 固件与测试](Firmware/STM32/) · [PX4 UART4 双路调速与 F407 接线](Firmware/STM32/README.md)
- [F103 专用接线与测试](Firmware/STM32/F103.md) · [接线图](Firmware/STM32/f103-uart4.svg)
- [单电机台架记录](Docs/STM32-Motor-Control.md)：早期独立测试，不代替双路带载验证。

在仓库根目录构建（需要 ARM GNU 工具链，只构建、不烧录）：

```sh
make -C Mercury-T/Firmware/STM32 all f103-dual-b8-b9
```

`build/track-motor.bin` 用于 F407，`build/f103-dual-b8-b9.bin` 用于 F103。两种板的引脚与镜像不可混用。
