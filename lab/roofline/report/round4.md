---
experiment_time: 2026-12-30
last_edit_time: 2027-01-01
description: 在 Ascend910_9362 逻辑设备 0 上独立校准 Copy 与 FP32 单链加法，扩展 Copy 扫描后冻结模型，再用 384 MiB Add 检验两种计算强度下的耗时预测。
conclusion: 带宽参考为 975.34 GB/s，加法吞吐参考为 1211.18 GFLOP/s。本轮 384 MiB 普通 Add 实测耗时比预测短 7.24% 至 8.02%，重复 64 次时比预测长 6.76% 至 6.77%。
---

# 第四轮　用 Copy 带宽和片上加法吞吐预测向量加耗时

[五轮综合报告](roofline.md) · [复现步骤](../README.md#实验路线)

对单个输入为 384 MiB 的 FP32 Add，先根据独立测得的搬运和计算速度预测耗时，再用预留样本检查预测偏差。两组样本的逻辑流量相同，分别在 UB 内执行 1 次和 64 次加法。

## 环境与计时

在 CANN Lab 的 aarch64 主机上进入 `/mnt/workspace/ai-kernel-101/lab/roofline`。使用[已核查的环境](environment.md)，CANN 9.1.0、驱动 25.5.5、PyTorch 2.10.0+cpu、torch-npu 2.10.0.post4，编译目标为 `dav-2201`。NPU 实测使用 `Ascend910_9362` 逻辑设备 0，平台返回 40 个 AIV、168 MiB L2 和每核 196352 字节可用 UB。

沿用[第三轮](e1-workers.md)的单缓冲基线。固定 40 个逻辑任务、每块 2048 个 FP32 元素、固定地址和单条累加链。每个配置预热 20 次，用同一 Stream 上的事件包围 50 次调用，报告五组单次折算时间的中位数。未开启 msprof。表中斜线两侧依次为首次测量和独立复测。时间均为 µs，容量均指单个输入。

云端 Git HEAD 为 `0367e63`，实验源码取自工作区。[内核](../src/kernels.cpp)、[运行脚本](../scripts/run.py)和共享库的 SHA256 前 12 位分别为 `3972e203c498`、`c7bc8bd34284` 和 `44e15e6d1fab`。扩展扫描另用一份临时脚本生成配置，未修改内核。下列命令省略日志重定向和运行后的检查，时间为 UTC+8。

## 初次校准

21:05:22 和 21:06:04 分别启动独立进程。每次按[原定顺序](../scripts/plan.py)执行三个 Copy 配置和八个 Add 配置。

```bash
base=results/2026-12-30/round4
for run in first repeat; do
  python3 scripts/run.py round4-calibrate --device 0 --workers 40 --output "$base/calibrate-$run"
done
python3 scripts/analyze.py "$base/calibrate-first" --repeat "$base/calibrate-repeat"
```

Copy 按 $8N/T$ 计算逻辑有效带宽。256、512、768 MiB 的测量值分别为 929.55 / 931.05、944.28 / 939.86、978.87 / 978.48 GB/s。三个点的极差除以中位数为 **5.22% / 5.05%**，两次均超过 5%。这三个点各自的复测值接近，但带宽仍随规模增长。此时保留验证集，未给出完整预测。

Add 固定单输入 256 MiB。每块只读入两个向量、写出一次结果，逻辑流量为 $12N$。第 1 次计算 $x+y$，后续每次在上一结果上加 $y$。单次调用共执行 $NR$ 次加法，计算强度为 $R/12$。

| R | FLOP/Byte | 耗时 µs | 吞吐 GFLOP/s |
| ---: | ---: | ---: | ---: |
| 1 | 0.0833 | 758.05 / 765.22 | 88.53 / 87.70 |
| 8 | 0.6667 | 901.93 / 901.94 | 595.24 / 595.24 |
| 16 | 1.3333 | 1234.61 / 1232.70 | 869.70 / 871.05 |
| 32 | 2.6667 | 2065.37 / 2065.19 | 1039.76 / 1039.85 |
| 64 | 5.3333 | 3788.92 / 3789.57 | 1133.56 / 1133.36 |
| 128 | 10.6667 | 7252.59 / 7252.51 | 1184.40 / 1184.41 |
| 256 | 21.3333 | 14184.30 / 14184.54 | 1211.19 / 1211.17 |
| 512 | 42.6667 | 28052.19 / 28052.37 | 1224.85 / 1224.84 |

$R=64,128,256$ 的相对极差为 6.55% / 6.57%。只有 $R=128,256,512$ 的窗口通过判据，相对极差为 3.34% / 3.34%。两次窗口中位数为 1211.19 和 1211.17 GFLOP/s，取两者的中位数 **1211.18 GFLOP/s**。该值包含 UB 访问、依赖链、同步和循环开销，只适用于这条 FP32 加法路径。

## 扩展 Copy 校准

保留原始扫描，按 256 MiB 步长把上限扩至 1536 MiB。21:07:25 和 21:07:59 分别从 256 MiB 重新扫描，只比较各自扫描内的连续三点。以下临时入口保存为 `$base/extend_copy.py`，从实验目录运行。它只替换当前进程的校准清单。结题时将原文件收录为 [scripts/extend_copy.py](../scripts/extend_copy.py)，复现时可直接用这个路径替换下文的 `"$base/extend_copy.py"`。

```python
import sys
sys.path.insert(0, "scripts")
import run
from plan import Case, MIB, cases

def expanded(stage, workers, l2_bytes=0):
    if stage == "round4-calibrate":
        for size in range(256,1537,256):
            yield Case("size","copy",size*MIB//4,workers)
    else:
        yield from cases(stage,workers,l2_bytes)

run.cases=expanded
run.main()
```

```bash
for run in first repeat; do
  python3 "$base/extend_copy.py" round4-calibrate --device 0 --workers 40 --output "$base/extended-$run"
done
python3 scripts/analyze.py "$base/extended-first" --repeat "$base/extended-repeat"
```

| 输入 MiB | 耗时 µs | 有效带宽 GB/s |
| ---: | ---: | ---: |
| 256 | 577.31 / 576.59 | 929.95 / 931.12 |
| 512 | 1137.32 / 1141.76 | 944.10 / 940.43 |
| 768 | 1645.71 / 1645.68 | 978.67 / 978.69 |
| 1024 | 2201.39 / 2202.15 | 975.51 / 975.18 |
| 1280 | 2763.80 / 2763.54 | 971.26 / 971.35 |
| 1536 | 3364.22 / 3369.17 | 957.50 / 956.09 |

| 连续三点 MiB | 相对极差 | 窗口中位数 GB/s | 两次均通过 |
| --- | ---: | ---: | --- |
| 256、512、768 | 5.16% / 5.06% | 944.10 / 940.43 | 否 |
| 512、768、1024 | 3.54% / 3.92% | 975.51 / 975.18 | 是 |
| 768、1024、1280 | 0.76% / 0.75% | 975.51 / 975.18 | 是 |
| 1024、1280、1536 | 1.85% / 1.97% | 971.26 / 971.35 | 是 |

按各合格窗口两次中位数的中位数排序，前两个合格窗口并列最高，均给出 **975.34 GB/s**。计算使用未舍入值。这是固定地址 Copy 的经验有效带宽，未测量物理 HBM 流量。

## 验证前记录的预测

21:08:39 将两个参考值和预测写入 `frozen.json`。384 MiB 对应 $N=100663296$ 个 FP32 元素。两组验证样本的读写总量均为 $12N=1207959552$ 字节。使用十进制 GB/s 和 GFLOP/s，时间折算为 µs。

$$
T_B=\frac{12N}{1000B},\qquad T_P=\frac{NR}{1000P},\qquad T_{model}=\max(T_B,T_P)
$$

模型转折点 $P/B=1.242$ FLOP/Byte，对应 $R\approx14.90$。这是两条参考线的交点，实际吞吐随重复次数逐步变化。

| R | FLOP/Byte | 搬运项 µs | 计算项 µs | 预测 µs | 主导项 |
| ---: | ---: | ---: | ---: | ---: | --- |
| 1 | 0.0833 | 1238.50 | 83.11 | 1238.50 | 搬运 |
| 64 | 5.3333 | 1238.50 | 5319.16 | 5319.16 | 计算 |

## 独立验证

21:08:50 和 21:09:06 分别启动验证进程。验证前后 `frozen.json` 的 SHA256 前 12 位均为 `45b522db754f`。下列命令直接列出从该文件取出的参考值。

```bash
B=975.3445802759975
P=1211.1786049178186
for run in first repeat; do
  python3 scripts/run.py round4-validate --device 0 --workers 40 --output "$base/validate-$run"
done
python3 scripts/analyze.py "$base/validate-first" --repeat "$base/validate-repeat"
for run in first repeat; do
  python3 scripts/analyze.py "$base/validate-$run" --bandwidth "$B" --add "$P"
done
```

相对偏差按 $(T_{measured}-T_{model})/T_{model}$ 计算。负值表示实测用时短于预测。

| R | 预测 µs | 实测 µs | 相对偏差 |
| ---: | ---: | ---: | ---: |
| 1 | 1238.50 | 1148.85 / 1139.17 | −7.24% / −8.02% |
| 64 | 5319.16 | 5679.24 / 5678.55 | +6.77% / +6.76% |

### 普通 Add 为什么比预测快

384 MiB Add 实际达到 1051.45 / 1060.39 GB/s，超过 Copy 的 975.34 GB/s。校准时的 256 MiB 普通 Add 也有 1062.33 / 1052.39 GB/s。[第二轮](e1-bandwidth.md)和[第三轮](e1-workers.md)在单缓冲下均观察到两读一写的 Add 有效带宽高于一读一写的 Copy。因此用 Copy 带宽直接估计 Add 的搬运项会高估本次耗时。这条经验线可以被其他读写模式超过。

### 重复 64 次为什么比预测慢

384 MiB 样本的计算吞吐为 1134.39 / 1134.52 GFLOP/s，与 256 MiB 同一重复次数下的 1133.56 / 1133.36 GFLOP/s 接近。模型使用的是重复 128 至 512 次时得到的 1211.18 GFLOP/s。虽然 $R=64$ 已越过模型交点，但这条路径的实测吞吐还在随 $R$ 增长。仅取两项最大值无法描述这个过渡过程。未采集流水线计数，无法进一步拆分搬运、同步和依赖等待的贡献。

## 实验结论

两次普通加法都比模型预测快，两次重复加法都比模型预测慢。偏差方向在复测中保持一致，本轮两个验证配置的最大绝对相对偏差为 8.02%。主导项由模型给出，未直接测量硬件瓶颈。结论限于当前逻辑设备、固定地址、40 个任务、Tile 2048、单缓冲和 FP32 单链加法。验证数据没有参与参考值选择。

[综合报告](roofline.md#转折区的偏差比验证点更大)回看本轮 256 MiB 校准曲线时发现，$R=16$ 的实测耗时比预测长约 39%。[第五轮](round5.md)沿用本轮冻结值，在 384 MiB 输入上复测 $R=1,64$，并增加 11 个配置。两次扫描的最大偏差均在 $R=15$，为 +42.54% / +42.27%。

本轮 6 个进程共记录 38 条正式计时，均写入 `complete`。两次初始校准各通过 75 次检查，两次扩展校准各通过 37 次，两次验证各通过 14 次，共 252 次，包括保护区和逐位核对。六次启动前设备快照均未列出运行进程，未持续记录频率与共享负载。日志记录了 LD_PRELOAD、ATB 库文件属主和内存分配填充警告。

## 文件位置

[测量摘要](round4.csv)包含 38 条记录，按 `stage`、`run`、`case_id` 关联各次运行。仅验证样本填写预测耗时和百分比偏差。原始目录 `results/2026-12-30/round4/` 已从云端整体回传，压缩包 SHA256 一致。本地 WSL 复算了各组的时间中位数、带宽、吞吐、参考值和预测偏差，三组复测分析及两份预测输出均与云端一致。

- `calibrate-{first,repeat}/`、`extended-{first,repeat}/`、`validate-{first,repeat}/` 各含 `run.jsonl`、`environment.txt`、`sha256.json`、`build.log`。同名日志和测量摘要位于上一级目录。
- `freeze.py` 和 `reference.json` 记录初始校准未通过的情况。`extend_copy.py`、`freeze_extended.py` 和 `frozen.json` 分别保存扩展入口、参考值计算和验证前的预测。`predictions-first.jsonl`、`predictions-repeat.jsonl` 是验证后的[分析脚本](../scripts/analyze.py)输出。
- `src/`、`scripts/` 和 `libroofline.so` 为实测代码和共享库快照。
