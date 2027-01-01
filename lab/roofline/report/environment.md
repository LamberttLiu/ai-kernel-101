---
experiment_time: 2026-12-30、2027-01-01
last_edit_time: 2027-01-01
description: 记录 CANN Lab 首次上板核查，并对照五轮实验的设备资源、构建指纹和测试版本。
conclusion: 五轮共 20 个进程均使用 Ascend910_9362 逻辑设备 0，均返回 40 个 AIV、20 个 AIC 和 168 MiB L2。内核与共享库指纹一致。
---

# Ascend910_9362 Roofline 上板环境核查

[五轮综合报告](roofline.md) · [复现步骤](../README.md#实验路线)

## 五轮共用的测量环境

五轮实验均使用进程内的逻辑设备 0，20 份运行日志中的设备型号均为 `Ascend910_9362`。`npu-smi` 显示的管理编号在前四轮为 NPU 2，在[第五轮](round5.md#环境与测量顺序)为 NPU 7。仅凭逻辑设备号无法确认跨轮是否使用同一块物理芯片。

对照各进程的 `run.jsonl` 和 `sha256.json`，五轮的 AIV、AIC、L2 和 UB 数值均与首次查询一致。[内核](../src/kernels.cpp)和共享库的 SHA256 前 12 位始终为 `3972e203c498` 和 `44e15e6d1fab`。下表列出实测时的主机脚本指纹。结题后脚本已按功能归并为六个模块，当前源码的指纹会随之变化。

| 测量日期 | 轮次 | 进程数 | `npu-smi` 管理编号 | 逻辑设备号 | `run.py` | `plan.py` |
| --- | --- | ---: | ---: | ---: | --- | --- |
| 2026-12-30 | 第一至第四轮 | 18 | 2 | 0 | `c7bc8bd34284` | `b8cba3b14ec6` |
| 2027-01-01 | 第五轮 | 2 | 7 | 0 | `42b804bf41a6` | `b5f23ba9f731` |

## 首次上板核查

以下命令和结果记录了 2026-12-30 在 CANN Lab 的 aarch64 容器中进行的首次环境核查。先用设备管理工具查看板卡，再用 PyTorch 和 ACL 查询进程可用的资源。

```bash
npu-smi info
npu-smi info -t board -i 2 -c 0
source ~/Ascend/cann-9.1.0/set_env.sh
bisheng --version
cmake --version
msprof --help
```

| 核查项 | 本次结果 |
| --- | --- |
| 板卡视图 | `npu-smi info` 显示 NPU 2，Chip 0、1 各 65536 MiB HBM。Chip 0 的板卡查询返回 NPU Name 9362，固件版本 NA。 |
| 进程视图 | torch-npu 可见 2 个逻辑设备。只使用逻辑设备 0，PyTorch 和 ACL 均返回 `Ascend910_9362`，PyTorch 报告总内存 65787658240 字节。 |
| 平台接口 | 20 个 AIC、40 个 AIV、L2 176160768 字节（168 MiB）、每核 UB 可用 196352 字节。平台配置文件的 UB 标称值为 196608 字节。 |
| 编译与运行 | aarch64，驱动和 npu-smi 25.5.5，CANN 9.1.0，bisheng 报告 clang 15.0.5，CMake 3.20.5，编译目标 `dav-2201`。首次核查执行了 `msprof --help`，[第一轮](round1.md)完成了实际采集。 |
| Python 环境 | Python 3.11.4，PyTorch 2.10.0+cpu，torch-npu 2.10.0.post4，NumPy 1.26.4。 |

未核实逻辑设备与物理 Chip 的逐一映射、频率和独占情况。复现时按当次查询结果核对设备资源。

## 编译并查询平台

在 `lab/roofline/` 下构建 [Ascend C 共享库](../src/kernels.cpp)。[设备查询脚本](../scripts/npu.py)加载共享库，调用 `device_info` 读取平台资源。

```bash
cmake -S src -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build
python3 -B scripts/npu.py
python3 -B -m unittest discover -s tests
```

构建输出为 `[100%] Built target roofline`。平台查询返回以下字段。

```json
{
  "index": 0,
  "visible_devices": 2,
  "soc": "Ascend910_9362",
  "aic": 20,
  "aiv": 40,
  "platform_l2_bytes": 176160768,
  "ub_bytes": 196352
}
```

加载 torch-npu 时出现 `libop_plugin_atb.so` 文件属主不一致的警告，设备查询完成。首次核查时 12 项 CPU 测试通过。[第五轮](round5.md#环境与测量顺序)增加了 5 项预测与配对检查，当时共 17 项通过。结题整理时又加入第四轮 Copy 补测配置检查，当时共 18 项。脚本归并后，[统一测试文件](../tests/test_roofline.py)覆盖正式扫描、模型和历史数据复算，当前测试数量以实际运行输出为准。这些 CPU 测试不计入 NPU 运行日志中的 1352 次输出检查。

## 根据设备资源确定扫描参数

- 以 40 个 AIV 为基准，第三轮扫描 1、2、4、8、16、20、40 个逻辑任务。每个配置按平台接口返回的 196352 字节检查 UB 需求。
- 第二轮地址轮换的目标工作集为 4 倍 L2，即 672 MiB。单输入为 16 MiB 时，Copy 每次读写 32 MiB，需要 21 组地址。Add 和 Triad 每次读写 48 MiB，需要 14 组。
- 合并 16、64、256 MiB 三档输入后，轮换组数为 21、14、6、4、2。第二轮每组计时执行 84 次，所有配置都能覆盖整数个轮换周期。

第四轮和第五轮均固定 40 个逻辑任务、Tile 2048、单缓冲和固定地址。第四轮用 256 MiB 输入校准加法吞吐，两轮的独立验证均使用单输入 384 MiB。
