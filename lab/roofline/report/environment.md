---
experiment_time: 2026-12-30
last_edit_time: 2026-12-30
description: 核查 CANN Lab 中逻辑设备 0 的资源，编译 Roofline 共享库并检查测量脚本。
conclusion: Ascend910_9362 的逻辑设备 0 提供 40 个 AIV 和 168 MiB L2。共享库编译和加载成功，12 项 CPU 测试通过。尚未执行 NPU 性能测量。
---

# Ascend910_9362 Roofline 上板环境核查

## 确认测量范围

在 CANN Lab 的 aarch64 容器中，先用设备管理工具查看板卡，再用 PyTorch 和 ACL 查询进程可用的资源。四轮实验都选择逻辑设备 0。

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
| 编译与运行 | aarch64，驱动和 npu-smi 25.5.5，CANN 9.1.0，bisheng 报告 clang 15.0.5，CMake 3.20.5，编译目标 `dav-2201`。已检查 `msprof --help`，采集能力待验证。 |
| Python 环境 | Python 3.11.4，PyTorch 2.10.0+cpu，torch-npu 2.10.0.post4，NumPy 1.26.4。 |

未核实逻辑设备与物理 Chip 的逐一映射、频率和独占情况。结论限于当前逻辑设备。实例切换后重新查询，按新容量调整计划。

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

加载 torch-npu 时出现 `libop_plugin_atb.so` 文件属主不一致的警告，设备查询完成。12 项 CPU 测试全部通过。内核输出校验、事件计时和 msprof 采集留到第一轮。

## 根据设备资源确定扫描参数

- 以 40 个 AIV 为基准，第三轮扫描 1、2、4、8、16、20、40 个逻辑任务。每个配置按平台接口返回的 196352 字节检查 UB 需求。
- 第二轮地址轮换的目标工作集为 4 倍 L2，即 672 MiB。单输入为 16 MiB 时，Copy 每次读写 32 MiB，需要 21 组地址。Add 和 Triad 每次读写 48 MiB，需要 14 组。
- 合并 16、64、256 MiB 三档输入后，轮换组数为 21、14、6、4、2。每组计时执行 84 次，所有配置都能覆盖整数个轮换周期。

完整配置和验收条件见[四轮实验设计](../README.md#实验路线)。
