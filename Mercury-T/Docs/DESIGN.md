# MT-01 · 履带式水陆空三栖无人机水面推进工程图设计规范

## Design Philosophy · 用途与阅读顺序

这份规范只覆盖水面推进方案和配套试验图。读图者要在装配台、户外手机和纸面上判断三件事。先找到机头、履带和推进器。再看每股水流、安装传力与线缆路径。最后核对哪些尺寸来自仓库、哪些需要带载测量，以及在什么情况下必须停机。第一屏优先放一个看得懂的主视图和一句可执行的结论。正文使用简体中文，符号紧邻中文定义。把功能边界放在标题附近，避免把提案误作制造图。

## Visual Language · 图像语言

以现有 F103 接线图的藏青字、蓝色信号和清楚的实物方位为起点，沿用上盖预览的深色石墨底和薄荷色选中态。机身轮廓以 [MT-01 壳体资料](../CAD/Hull/) 为准，未确定的接口标为待测。优先使用矢量轮廓、轻微色块分面、少量剖线和对齐的尺寸线。履带要表现连续带面与轮组，推进器要表现轴向、护圈和固定支架。不要把抽象色块当成机械总成。留白隔离文字，标引线在空白处折转，箭头不能指向相邻零件。制图方向随图明确标示。俯视机头向上，前端为 −Y，机尾为 +Y，底面 Z=0。机体左、右以面朝机头为准。水流向后、前推力向前，分开写明物理量。侧视有独立方向标和水线。实线尺寸必须有仓库依据，未知间距用变量、虚线及“待测”文字。全局标出示意非等比。大幅图可作局部放大。

## Color System · 颜色、层级与材质

使用 tokens.json 中成对的 light / dark 语义。浅色纸面出图，白色承载主要信息，深蓝灰是已有结构与正文。深色图面沿用现有预览的 --bg、--panel、--ink、--muted、--line、--mint 名称，分别对接背景、表面、文字、次要文字、边框与强调语义。青绿实形加编号是候选新增模块，水蓝实线带箭头是流向，浅蓝填充是水，琥珀色虚线或斜纹加“待测”表示净空与风险。危险红只用于必须断电、停机或禁止操作的提示。暗色重配明度，禁止滤镜反相。阴影只用于浮起的交互控件，机械件靠轮廓与重叠关系区分。信息层用细分隔线和留白，避免大面积渐变、玻璃效果、仪表盘装饰及营销话术。

## Typography & Spacing · 排印与版式

采用本机中文无衬线字体，数字和轴名用等宽字体及等宽数字，符号与量纲不拆行。标题 36–48 px，图题 24 px，正文 16–18 px，关键引线说明至少 14 px，12 px 仅用于不影响操作的索引。正文行高 1.55 到 1.75，标题 1.2。4 px 为基距，相关文字相隔 8 px，构件间留 16–24 px，分区间留 32–48 px。圆角 3 或 6 px，图签小且端正。各视图编号和左缘对齐。画板写明真实宽高，尽量在一张纸内讲清机械关系。阅读版在窄屏按物理顺序纵排，细图允许原图放大且配等义文字，打印保留引线与图例。

## Motion, Interaction & Accessibility · 交互、可访问性与审校

静态工程图不需要动画、模拟控制器或装饰按钮。若有链接，使用有意义的可见文字、下划线和键盘焦点，独立触控目标至少 44 px。无需悬停才能查看任何尺寸。支持浏览器放大和减少动态效果，颜色不能单独表达状态。每张 SVG 有 title、desc，文档提供等义说明。正文两种主题目标对比度不低于 4.5:1。打印和灰度下以虚实、编号和文字区分。逐图审查所有箭头、文字遮挡、信息裁切、边距和单位。

## 数据边界与校核

使用 [MT-01 机型说明](../README.md)、本机型壳体图纸和 [F103 接线指南](../Firmware/STM32/F103.md)。无碳板承力电子舱属于 MW-01，不能把其肩座、侧梁、推杆耳座、尺寸或验证结果当作 MT-01 的设计依据。外包络不能用于估算有效排水量。实物质量、浮心、稳性、动态水线、可用间距、拖力和续航须分开标注。图纸代号对应文档中的测量动作。新增控制、电调、浮体及防水须注明设计状态。没有实测不得标注已适配、已通过、可飞或可浸水。先断电配重验证，再做有系留、能独立断电的试验。

## Components · 图元与语义对应

| Meaning | Constraint | Drawing convention |
| --- | --- | --- |
| Existing frame · 已有结构 | Show only the load path confirmed by MT-01 drawings. | Neutral outlines, thin detail lines and open webs. |
| Proposed module · 候选模块 | Distinguish the proposed bracket from the existing hull. | Teal geometry, explicit part name and a solid leader with terminal dot. |
| Reference dimension · 设计基准 | Cite the specific assembly, orientation and units. | Opposed tips between extension lines. Keep the number clear of both lines. |
| Field measurement · 待测 | Describe where both measurement endpoints lie. | A dashed witness line, variable and Chinese label. |
| Section · 剖面 | Show the least submerged edge and the nearest obstacle. | Water tint ends at the surface. Hatch or label the clearance region. |
| Safety condition · 限制 | Put the stop action beside its trigger. | Action verb and high contrast rule, legible without colour. |

## Surfaces & Elevation · 图层关系

A paper sheet has one plane. The hardware silhouette, ink notes and witness lines each occupy a distinct visual layer. Put flow arrows behind labels, keep orientation marks clear of dimension lines, and use interrupted strokes where a leader crosses a hidden edge. When depicting two working positions, label them separately so a dashed outline cannot be mistaken for a second installed device. Each view must remain intelligible on its own when cropped.

## Verification · 交付检查

Read the plate once as an installer looking for fasteners and once as an operator looking for safe states. Check every quoted dimension against its source. Confirm that a forward command produces aft flow on both sides. Cross-check any example with its stated units and inputs. Never use a static pull rating as evidence of cruising speed. Test the saved rendering in a narrow viewport, at print size and with the chosen light and dark palettes.