# 技术插图绘制规范

文章截图原件统一保存在 [screenshots/](screenshots/)，正文直接引用原图。程序绘制的插图由 [src/](src/) 中的脚本生成到 [gen/](gen/)。下文的画布、字体和导出规范适用于程序绘图。

## 主要规范

| 项目 | 要求 |
| --- | --- |
| 画布 | 1920 × 1080 px，100 DPI，白色不透明背景。PNG 与 SVG 共用布局，保留完整画布。 |
| 标题 | 上行 48 px，中文用思源黑体 Bold，拉丁字符用 Inter Bold。下行英文用 Inter Medium，28 px，`#59636D`。两行水平居中。 |
| 标注 | 中文用思源黑体 Regular，英文与技术术语用 Inter Regular。双语标注默认中文在上、英文在下，分别为 28 px 和 25 px，框内两行整体居中。 |
| 字号 | 使用整数像素。主要标注 28–34 px，辅助英文 24–26 px，次要注释 22–24 px。小框可缩至 20–21 px，关键数值可放大至 36–40 px。 |
| 等宽文字 | 代码、文件名、地址、数字和算式用 Cascadia Code Regular。行内等宽文字用成对反引号标记，整行用 `role="code"`。 |
| 配色 | 天蓝 `#00B0F0` 表示主要流程和对象，红色 `#C00000` 强调约束、依赖或等待，其余文字和结构用黑白灰。 |
| 水印 | 画布顶部和底部各一行，水平居中。使用 Cascadia Code Regular，18 px，`#CFD3D7`。文案由 [theme.py](src/theme.py) 的 `WATERMARK` 统一维护。 |

- **图形语义**　用箭头标明方向，配合文字、线型或形状区分不同关系，确保灰度下仍可辨认。
- **数据表达**　区分概念示意、模型预测与实测结果。预测用虚线，实测用点或实线。图注注明数据来源、单位、适用条件和必要限制。
- **命名与引用**　按正文出现顺序从 `fig1` 编号，脚本名为 `两位篇次-fig序号-英文主题.py`。PNG、SVG 与脚本同名，正文引用 PNG 并在图下标注图号和图注。

## 生成流程

1. 在仓库根目录安装[固定依赖](requirements.txt)，按[字体与来源](#字体与来源)准备字体。
2. 在 [src/](src/) 中编写绘图脚本，复用 [theme.py](src/theme.py) 的画布、文字、图形和导出函数。坐标与字号均以像素指定，字号按 `pt = px × 72 / DPI` 换算。
3. 运行 `python docs/assets/figures/render.py <脚本名>`，脚本名不含目录和扩展名，可指定多个。不传参数时，[render.py](render.py) 会重新生成全部编号插图，覆盖 [gen/](gen/) 中的同名文件。
4. 导出时自动检查文字是否超出画布。按正文显示尺寸复查遮挡、字号、箭头方向和图注。SVG 文字已转为路径，修改文字时应更新源码并重新导出。

## 字体与来源

字体默认放在 `.local/figure-fonts/`，可用 `FIGURE_FONT_DIR` 指定其他目录。仅使用已获授权的字体，下载和生成的字体文件保留在本地。

| 字体来源 | 本地文件 |
| --- | --- |
| [思源黑体 2.005R 简体中文](https://github.com/adobe-fonts/source-han-sans/tree/2.005R/OTF/SimplifiedChinese) · [许可](https://github.com/adobe-fonts/source-han-sans/blob/2.005R/LICENSE.txt) | `SourceHanSansSC-Regular.otf`、`SourceHanSansSC-Bold.otf` |
| [Inter 4.001](../brand/digital-banner/fonts/Inter.ttf) · [许可](../brand/digital-banner/fonts/Inter-OFL.txt) | `Inter-400.ttf`、`Inter-500.ttf`、`Inter-700.ttf` |
| [Cascadia Code v2407.24](https://github.com/microsoft/cascadia-code/releases/tag/v2407.24) | `CascadiaCode-Regular.ttf` |

使用 FontTools 将 Inter 可变字体固定为 `opsz=14`，分别以 `wght=400`、`500`、`700` 导出静态字重。使用 `legacy=True` 的脚本还需华文中宋、微软雅黑和 Cascadia Code，字体路径可分别通过 `FIGURE_TITLE_CHINESE_FONT`、`FIGURE_CHINESE_FONT`、`FIGURE_ENGLISH_FONT` 指定。


## 架构与模型资料

- [昇腾官方基本架构，CANN 商用版 8.0.RC3](https://www.hiascend.com/doc_center/source/zh/canncommercial/80RC3/developmentguide/opdevg/Ascendcopdevg/atlas_ascendc_10_0008.html)说明耦合架构与分离架构的区别。
- [昇腾产品形态说明，60rc1 文档路径](https://www.hiascend.com/doc_center/source/zh/mindcluster/60rc1/description/productform/昇腾产品形态说明.pdf)给出 Host CPU 通过 PCIe 连接昇腾 Device 的系统形态。
- [Ascend C 异构系统](https://asc.gitcode.com/guide/programming_guide/programming_model/heterogeneous_system.html)说明两侧的内存空间、数据复制和 Kernel 下发。2026-11-15 查阅的开发预览页标示分支 `master`、提交 `b31f8bdaed16`，构建于 2026-11-12，包含未提交修改。
- [NPU 架构版本 2201](https://asc.gitcode.com/guide/programming_guide/advanced_programming/hardware_implementation/architecture_spec/npu_arch_2201.html)用于核对 AIC／AIV、GM 交接及存储说明。在线文档未固定版本，实际容量与通路需按目标设备核对。
- [NVIDIA A100 架构白皮书](https://images.nvidia.com/aem-dam/en-zz/Solutions/data-center/nvidia-ampere-architecture-whitepaper.pdf) V1.0 第 20—23 页用于对照 A100 的 SM 与 Tensor Core 组织方式。
- [Ampere 调优指南](https://docs.nvidia.com/cuda/ampere-tuning-guide/index.html)用于核对 Tensor Core 与异步复制能力，在线文档未固定版本。
- [Roofline 原始技术报告](https://www2.eecs.berkeley.edu/Pubs/TechRpts/2008/EECS-2008-134.html)与 [Berkeley Lab 模型说明](https://amcr.lbl.gov/departments/computer-science-department/ppan/roofline-performance-model/)介绍计算强度与性能上限之间的关系。图中两条计算屋顶和分块流量公式用于示例推导。

