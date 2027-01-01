# Ascend910_9362 上的 FP32 向量加 Roofline 实验

**已结题。** [五轮综合实验报告](report/roofline.md)汇总 210 条正式计时、1050 组时间、1352 次检查和 8 张图。五轮均使用 CANN Lab 中的 Ascend910_9362 逻辑设备 0，使用 CANN 9.1.0 和 `dav-2201` 编译目标。

用 Copy 带宽和长链加法吞吐估算向量加耗时，第四轮两个独立验证配置的最大绝对相对偏差为 8.02%。第五轮在交点附近增加采样后，升序和降序都在 $R=15$ 测得最大偏差，实测耗时比预测长 **42.54% / 42.27%**。$R$ 表示每个元素在片上执行的加法次数。

## 实验路线

五轮共用[向量内核](src/kernels.cpp)、[运行入口](scripts/run.py)和[分析入口](scripts/analyze.py)。下表按执行顺序列出各轮记录。分轮报告保留测量时的归档路径，命令按当前入口展示。复跑请使用本文的新目录。配置数按单次扫描计，各子集独立运行两次。第一轮的两次独立 E0 核查分别使用普通计时和 msprof 采集。第四轮的两个验证配置在第五轮作为同期对照复测。

| 轮次与报告 | 主要对照 | 单次配置数 | 数据 |
| --- | --- | ---: | --- |
| [第一轮](report/round1.md) | E0 事件计时、设备任务时间与 smoke 校验 | 1 + 9 | [时间线与结果摘录](report/round1.md) |
| [第二轮](report/round2.md) | 固定和轮换地址、工作集规模 | 18 + 18 | [带宽](data/round2-bandwidth.csv) |
| [第三轮](report/round3.md) | 逻辑任务数、单缓冲和双缓冲 | 21 + 6 | [并行度](data/round3-workers.csv)、[缓冲](data/round3-buffers.csv) |
| [第四轮](report/round4.md) | 初始校准、Copy 补测、冻结参考值后独立验证 | 11 + 6 + 2 | [测量](data/round4.csv)、[偏差](data/round4-deviation.csv) |
| [第五轮](report/round5.md) | 384 MiB 升序和降序，11 个新点和 2 个同期对照 | 13 | [预测](data/round5-predictions.csv)、[配对结果](data/round5.csv) |

## 目录与离线复核

- [src/](src/) 保存 Ascend C 内核和 CMake 配置。
- [scripts/](scripts/) 中，[plan.py](scripts/plan.py) 定义五轮配置，[run.py](scripts/run.py) 构建并执行，[npu.py](scripts/npu.py) 管理设备和计时，[checks.py](scripts/checks.py) 生成输入和校验结果，[model.py](scripts/model.py) 定义冻结参数和 Roofline 公式，[analyze.py](scripts/analyze.py) 负责日志分析与数据复算。
- [tests/test_roofline.py](tests/test_roofline.py) 集中运行 CPU 测试，检查配置、参考计算、计时统计、冻结预测和升降序配对。合成计时只用于 CPU 测试。
- [data/](data/) 保存公开的测量摘要、冻结预测和偏差数据。[分析入口](scripts/analyze.py)从第四轮测量摘要生成 `round4-deviation.csv`。
- [report/](report/) 保存环境核查、[五轮综合报告](report/roofline.md)和按轮次编号的分轮报告。第一轮的计时与采集结果直接列在[第一轮报告](report/round1.md)中。
- `results/` 保存本地原始记录。前四轮位于 `2026-12-30/round1/` 至 `round4/`，第五轮位于 `2027-01-01/round5-1055/`。这些目录不随仓库分发。

以下命令从 `lab/roofline/` 执行。运行入口以轮次和子集命名。原始日志中 `E0` 和 `smoke` 对应第一轮，`E1` 的四个子集分属第二、三轮。第四轮补测原来与初次校准共用阶段名，现独立命名为 `round4-copy-extended`。分析入口可以直接读取原始日志。

| 轮次 | `python3 scripts/run.py` 后的子命令 | 每组调用次数 |
| --- | --- | ---: |
| 第一轮 | `round1-timing`、`round1-smoke` | 50 |
| 第二轮 | `round2-rotation`、`round2-size` | 84 |
| 第三轮 | `round3-workers`、`round3-buffers` | 50 |
| 第四轮 | `round4-calibrate`、`round4-copy-extended`、`round4-validate` | 50 |
| 第五轮 | `round5-validate --order asc`、`round5-validate --order desc` | 50 |

CPU 测试需要 Python 和 NumPy。预览加 `--dry-run`，只打印配置，不加载 NPU 运行时。

```bash
python3 -m unittest discover -s tests -v
python3 scripts/run.py round1-smoke --dry-run
out=$(mktemp -d)
python3 scripts/analyze.py --deviation --csv "$out/round4-deviation.csv"
cmp "$out/round4-deviation.csv" data/round4-deviation.csv
python3 scripts/analyze.py --check-predictions
python3 scripts/run.py round5-validate --order asc --dry-run
python3 scripts/run.py round5-validate --order desc --dry-run
```

从公开 CSV 复算偏差和重绘全部八张图，见[综合报告的复核步骤](report/roofline.md#复核与文件位置)。无需上板或下载原始日志。

`--check-predictions` 只核对公开预测表。`--deviation` 从 `data/round4.csv` 复算偏差。第四轮偏差复算和第五轮配对分析的 `--csv` 都要求使用新的输出文件。复算和配对分析保留历史数值精度，不用验证结果重新拟合参数。

## 上板复现准备

在装有配套 PyTorch、torch-npu、NumPy、CMake 和 msprof 的 aarch64 主机上执行。以下 Bash 命令在同一 Shell 中按顺序运行，使用新目录，避免覆盖历史数据。先核对[五轮实验环境与设备编号](report/environment.md)。板卡查询使用当次 `npu-smi info` 显示的管理编号，运行脚本使用逻辑设备 0。

```bash
source ~/Ascend/cann-9.1.0/set_env.sh
set -e
npu-smi info
cmake -S src -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --verbose
python3 scripts/npu.py
base="results/$(date +%F)/replay-$(date +%H%M%S)"
```

本次设备查询返回 40 个 AIV、20 个 AIC、168 MiB L2、每核可用 UB 196352 字节。复跑前核对设备资源、可用内存和共享负载。运行入口会自动构建 Release 共享库。每个输出目录必须尚未创建。

## 第一轮　核查计时与正确性

```bash
python3 scripts/run.py round1-timing --output "$base/e0"
python3 scripts/analyze.py "$base/e0"
msprof --output="$base/profile" \
  --application="python3 scripts/run.py round1-timing --output $base/profile/events"
```

按[第一轮时间线](report/round1.md)核对同一 Stream 中的 `copy_tiles`。排除一次短向量检查和 20 次预热，核对五组共 250 次正式调用。采集会改变任务间隔，后续扫描统一使用未开启 msprof 的事件时间。

```bash
for run in first repeat; do
  python3 scripts/run.py round1-smoke --output "$base/smoke-$run"
done
python3 scripts/analyze.py "$base/smoke-first" --repeat "$base/smoke-repeat"
```

`smoke` 包含 E0、单输入 64/256/512 MiB 的 Copy、单输入 1 MiB 且 $R=1,128,256,512$ 的 Add 和预留的 96 MiB Add。首轮只核查流程，不冻结参考值。

## 第二轮　对照地址复用与工作集规模

先比较固定地址与轮换地址，再扫描 Copy、Add 和 Triad 的固定地址工作集。轮换组数为 $S=\max(2,\lceil4L_2/Q\rceil)$，$Q$ 为一次调用的逻辑字节量。目标工作集至少为 672 MiB。地址对照预热 24 次，规模扫描预热 20 次。每组 84 次，覆盖 21、14、6、4、2 组地址的整数个轮换周期。

```bash
for series in rotation size; do
  for run in first repeat; do
    python3 scripts/run.py "round2-$series" --output "$base/$series-$run"
  done
  python3 scripts/analyze.py "$base/$series-first" --repeat "$base/$series-repeat"
done
```

## 第三轮　扫描并行度与缓冲方式

单输入 256 MiB，Tile 2048，地址固定。单缓冲扫描 1、2、4、8、16、20、40 个逻辑任务，再固定 40 个任务比较单缓冲和双缓冲。

```bash
for series in workers buffers; do
  for run in first repeat; do
    python3 scripts/run.py "round3-$series" --output "$base/$series-$run"
  done
  python3 scripts/analyze.py "$base/$series-first" --repeat "$base/$series-repeat"
done
```

## 第四轮　校准、补测与独立验证

固定 40 个任务、Tile 2048、单缓冲、固定地址和 FP32 单链。先校准 256、512、768 MiB 的 Copy 和 256 MiB 的重复加法。原始 Copy 三点的相对极差为 5.22% / 5.05%，均超出 5% 判据，因此保留验证集，使用[补测配置](scripts/plan.py)重新扫描 256 至 1536 MiB，步长 256 MiB。

```bash
for run in first repeat; do
  python3 scripts/run.py round4-calibrate --output "$base/calibrate-$run"
done
python3 scripts/analyze.py "$base/calibrate-first" --repeat "$base/calibrate-repeat"
for run in first repeat; do
  python3 scripts/run.py round4-copy-extended --output "$base/extended-$run"
done
python3 scripts/analyze.py "$base/extended-first" --repeat "$base/extended-repeat"
```

核对同一曲线上连续三点的极差除以中位数，两次均不超过 5% 才接受该窗口。对每个合格窗口取两次窗口中位数的中位数，选最高值。[第四轮记录](report/round4.md#扩展-copy-校准)保留了窗口选择和验证前的预测。下面用 `--frozen` 读取 [model.py](scripts/model.py) 中原实验冻结的带宽与吞吐参考值，复测数据与原始校准分开保存。

```bash
for run in first repeat; do
  python3 scripts/run.py round4-validate --output "$base/validate-$run"
  python3 scripts/analyze.py "$base/validate-$run" --frozen
done
python3 scripts/analyze.py "$base/validate-first" --repeat "$base/validate-repeat"
```

## 第五轮　独立验证经验 Roofline 的转折区

保持第四轮参数，单输入 384 MiB，$R=1,4,8,12,14,15,16,20,24,32,64,128,256$。其中 1 和 64 为同期对照。运行入口在构建前写出本次顺序的 `predictions.csv`。两个方向分别启动独立进程。

```bash
python3 scripts/analyze.py --check-predictions
python3 scripts/run.py round5-validate --order asc --output "$base/asc"
python3 scripts/run.py round5-validate --order desc --output "$base/desc"
python3 scripts/analyze.py "$base/asc" --repeat "$base/desc" \
  --csv "$base/round5.csv" > "$base/analysis.jsonl"
```

### 第五轮分析与绘图

逐点计算 $e=T_{measured}/T_{model}-1$，以百分数报告，正值表示实测耗时比预测长。预先约定两次都满足 $e(16)>\max(0,e(8),e(32))$ 时，确认复现第四轮的局部增大趋势。分别报告 11 个新点和全部 13 个点的最大绝对相对偏差，保留原始 `case_id` 和扫描方向。

`desc_vs_asc_pct` 以同期升序耗时为分母，`vs_round4_pct` 以第四轮同配置两次耗时的算术均值为分母。[第五轮报告](report/round5.md)列出全部配对数据和转折区的组内波动。

将复跑结果回传到本地同名目录后，在[绘图环境](../../docs/assets/figures/README.md#生成流程)中把 `base` 指向复跑目录。[绘图脚本](../../docs/assets/figures/src/roofline_round5.py)默认写入仓库的成图目录。

```bash
python3 ../../docs/assets/figures/src/roofline_round5.py "$base/round5.csv"
```

## 测量与计数约定

每次调用中，Copy 的逻辑流量为 $8N$ 字节，Add 和 Triad 为 $12N$ 字节。Triad 执行 $2N$ 次浮点运算。重复加法在 UB 中复用输入，运算量为 $NR$，计算强度为 $R/12$ FLOP/Byte。逻辑流量不代表实测 HBM 流量。

默认预热 20 次，再测五组，每组 50 次，第二轮按上文调整。取同一 Stream 上事件组时长除以调用次数，再取五组的中位数。输入准备、主机与设备间传输、[结果校验](scripts/checks.py)均在计时区间外。每条正式计时对应 6 次全量检查，分别在预热后和五组计时后进行。每个进程首次遇到一种算子、累加链数、Tile、缓冲数和重复次数的组合时，还会用 104 个元素检查输出及保护区。五轮共计 1260 次全量检查和 92 次短向量检查。

每次运行的 `environment.txt`、`build.log`、`sha256.json` 分别记录环境、构建过程和文件指纹。`run.jsonl` 以 `case_id` 关联配置、校验、分组时间和汇总。仅分析具有 `complete` 标记的记录，配对时核对环境、配置和构建指纹。
