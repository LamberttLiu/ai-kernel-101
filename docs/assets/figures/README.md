# 技术插图绘制规范

文章截图原件统一保存在 [screenshots/](screenshots/)，正文直接引用原图。程序绘制的插图由 [src/](src/) 中的脚本生成到 [gen/](gen/)。下文的画布、字体和导出规范适用于程序绘图。

## 主要规范

下表列出默认横版的尺寸与样式，手机阅读版的尺寸见[移动端绘图规范](#移动端绘图规范)。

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

## 移动端绘图规范

手机阅读版与横版共用图号、文件名和技术内容。横版源码和成图仍在 [src/](src/) 和 [gen/](gen/)，移动端分别放在 [src/mobile/](src/mobile/) 和 [gen/mobile/](gen/mobile/)。原始截图沿用 [screenshots/](screenshots/)。

画布宽度固定为 1080 px。按信息的阅读方向选择宽高比。

| 用途 | 宽高比 | PNG 与 SVG 尺寸 |
| --- | --- | --- |
| 默认 | 4∶5 | 1080 × 1350 px |
| 复杂流程图 | 3∶4 | 1080 × 1440 px |
| 简单结构图、需要两行 API 标注的双泳道时间轴 | 1∶1 | 1080 × 1080 px |
| 时间轴、数组、矩阵 | 4∶3 | 1080 × 810 px |

| 项目 | 移动端要求 |
| --- | --- |
| 画布与配色 | 纯白背景，左右各留至少 40 px。冰蓝色 `#00B0F0` 强调主要对象，红色 `#C00000` 突出关键依赖、执行步骤或警示。上下均不加水印。 |
| 标题 | 第 01 篇的七张图均采用双语标题，分两行居中。中文主标题用 54 px 粗体，下方加与标题等宽的 5 px 冰蓝色下划线。英文副标题用 33 px 中等字重。 |
| 标注与留白 | 正文 31–35 px，辅助文字 29–30 px，分组标题 36–40 px，左右留白约 64 px。图 2 的主体名称和关键数据放大到 46–48 px。正文只保留必要的英文术语、代码、文件名和单位。 |
| 阅读顺序 | 主流程自上而下。并列路径从同一起点分叉，避免把独立步骤画成串行。箭头需落在对应对象上，保留实线、虚线与高亮的含义。 |
| 验收 | 与横版逐项核对术语、数据、箭头和图注。按 320、390、430 px 屏宽各扣除左右 16 px 边距预览，检查可读性及相邻分组的间距。 |

### 移动端生成

[移动端绘图工具](src/mobile/theme.py) 共用横版字体，用 FontTools 将文字转换为 SVG 路径，再用 Node.js 的 sharp 从同一份 SVG 渲染 PNG。每次生成均保存同名 SVG 和 PNG，公众号稿引用 PNG。使用 `Page("中文标题", "English subtitle")` 默认生成 4∶5 画布，复杂流程图可指定 `ratio="3:4"`。安装[固定依赖](requirements.txt) 后，若本机没有可用的 sharp，可在仓库根目录执行 `npm install --no-save --package-lock=false --prefix docs/assets/figures sharp@0.35.6`（样板使用 Node.js 24）。

```sh
# 生成所有已提供移动端布局的插图
python docs/assets/figures/render.py --layout mobile

# 指定单张插图
python docs/assets/figures/render.py --layout mobile 01-fig2-elf-fatbin-reloc
```

| 第 01 篇样图 | 宽高比 | 排版说明 |
| --- | --- | --- |
| [图 1 · CPU 与昇腾 NPU 之间的数据流](gen/mobile/01-fig1-cpu-npu-dataflow.png) · [SVG](gen/mobile/01-fig1-cpu-npu-dataflow.svg) | 3∶4 | 红色虚线从 CPU 指向 NPU，冰蓝色实线连接两侧内存。下方用两行展示 AI Core 0、1、…、N，浅蓝和浅红分别表示向量单元和矩阵单元。 |
| [图 2 · 链接前后的 Device ELF](gen/mobile/01-fig2-elf-fatbin-reloc.png) · [SVG](gen/mobile/01-fig2-elf-fatbin-reloc.svg) | 3∶4 | 上下对照链接前后的文件布局。红色标签标出起始偏移，浅蓝色带连接两块等宽的 Device ELF，突出 7152 字节逐字节一致。底部展开内部结构。 |
| [图 3 · Host 与 Device 的异步执行](gen/mobile/01-fig3-host-kernel.png) · [SVG](gen/mobile/01-fig3-host-kernel.svg) | 1∶1 | 保留横向双泳道，四个完整调用用 28 px 等宽字分两行错开排列。① 启动调用返回、② 核函数执行完成、③ 流同步成功返回与图注对应。 |
| [图 4 · 三种执行路径](gen/mobile/01-fig4-run-paths.png) · [SVG](gen/mobile/01-fig4-run-paths.svg) | 3∶4 | CPU、SIM、NPU 构建各用一个细边框，框间留白 54 px。每组中，执行者与上方蓝色的代码区域对齐。 |
| [图 5 · CPU 子进程](gen/mobile/01-fig5-cpu-block-processes.png) · [SVG](gen/mobile/01-fig5-cpu-block-processes.svg) | 3∶4 | 冰蓝色标出本机函数和子进程分工，红色标出父进程调用 `waitpid()` 等待的位置。 |
| [图 6 · SIM 仿真模型](gen/mobile/01-fig6-sim-runtime.png) · [SVG](gen/mobile/01-fig6-sim-runtime.svg) | 3∶4 | 与图 5 对齐 Host ELF 和动态库。红色突出 `NEEDED` 指向的两份仿真库和注册、发射的先后顺序。冰蓝色标出 Device ELF 和示例 Block 3。 |
| [图 7 · 向量加法尾块与越界](gen/mobile/01-fig7-vector-add-tail.png) · [SVG](gen/mobile/01-fig7-vector-add-tail.svg) | 3∶4 | 上方用 2 × 4 布局保留全部 8 个 Block，按比例缩短尾块 Block 7；浅蓝梯形放大有效区间 `[896, 1000)`，完整保留 `x`、`y`、`z` 行、箭头、运算条及右侧 24 个越界位置 `[1000, 1024)`。 |

## 生成流程

1. 在仓库根目录安装[固定依赖](requirements.txt)，按[字体与来源](#字体与来源)准备字体。
2. 在 [src/](src/) 中编写绘图脚本，复用 [theme.py](src/theme.py) 的画布、文字、图形和导出函数。坐标与字号均以像素指定，字号按 `pt = px × 72 / DPI` 换算。
3. 运行 `python docs/assets/figures/render.py <脚本名>`，脚本名不含目录和扩展名，可指定多个。不传参数时，[render.py](render.py) 会重新生成全部横版编号插图，覆盖 [gen/](gen/) 中的同名文件。移动端单独使用 `--layout mobile`，两种布局互不覆盖。
4. 导出时自动检查文字是否超出画布。按正文显示尺寸复查遮挡、字号、箭头方向和图注。SVG 文字已转为路径，修改文字时应更新源码并重新导出。

## Roofline 实验配图

[五轮综合实验报告](../../../lab/roofline/report/roofline.md)的图 1 至图 5共用[绘图源码](src/roofline_experiment.py)。输入来自实验报告目录中的[工作集与地址对照](../../../lab/roofline/report/e1-bandwidth.csv)、[任务数扫描](../../../lab/roofline/report/e1-workers.csv)、[缓冲对照](../../../lab/roofline/report/e1-buffers.csv)和[校准与验证](../../../lab/roofline/report/round4.csv)。参考线只使用校准点，独立验证样本单独标记。图号按实验报告内的出现顺序排列。

| 报告配图 | 绘图入口 | 导出 |
| --- | --- | --- |
| 图 1 · 工作集规模与地址复用 | [源码](src/02-fig12-address.py) | [PNG](gen/02-fig12-address.png) · [SVG](gen/02-fig12-address.svg) |
| 图 2 · 并行度与双缓冲的收益 | [源码](src/02-fig13-parallel.py) | [PNG](gen/02-fig13-parallel.png) · [SVG](gen/02-fig13-parallel.svg) |
| 图 3 · Copy 和单链加法的参考值 | [源码](src/02-fig14-calibrate.py) | [PNG](gen/02-fig14-calibrate.png) · [SVG](gen/02-fig14-calibrate.svg) |
| 图 4 · FP32 向量加法的经验 Roofline | [源码](src/02-fig15-roofline.py) | [PNG](gen/02-fig15-roofline.png) · [SVG](gen/02-fig15-roofline.svg) |
| 图 5 · 校准与独立验证的耗时偏差 | [源码](src/02-fig16-residual.py) | [PNG](gen/02-fig16-residual.png) · [SVG](gen/02-fig16-residual.svg) |

```sh
python3 docs/assets/figures/render.py 02-fig12-address 02-fig13-parallel 02-fig14-calibrate 02-fig15-roofline 02-fig16-residual
```

### 第五轮转折区验证图

综合报告的图 6 至图 8 来自[第五轮报告](../../../lab/roofline/report/round5.md)，对比 384 MiB 输入下升序和降序的测量结果。[绘图脚本](src/roofline_round5.py)读取[测量前预测](../../../lab/roofline/report/round5-predictions.csv)、[第四轮数据](../../../lab/roofline/report/round4.csv)和[第五轮配对结果](../../../lab/roofline/report/round5.csv)。在仓库根目录单独执行。

```bash
python3 docs/assets/figures/src/roofline_round5.py lab/roofline/report/round5.csv
```

| 图号 | 内容 | 成图 |
| --- | --- | --- |
| 02-17 | 单链加法吞吐与经验 Roofline | [PNG](gen/02-fig17-round5-throughput.png) · [SVG](gen/02-fig17-round5-throughput.svg) |
| 02-18 | 实测耗时与搬运、计算时间估计 | [PNG](gen/02-fig18-round5-time.png) · [SVG](gen/02-fig18-round5-time.svg) |
| 02-19 | 耗时预测偏差与转折区峰值 | [PNG](gen/02-fig19-round5-error.png) · [SVG](gen/02-fig19-round5-error.svg) |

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

