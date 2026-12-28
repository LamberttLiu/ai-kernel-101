---
experiment_time: 2026-11-15
last_edit_time: 2026-12-28
description: 记录在无昇腾板卡的 WSL2 环境中运行 NPU 模式的 Ascend C Hello World 时发生的 ACL 初始化错误。
conclusion: demo 构建成功。运行时 aclInit 返回 500000，Host 在发射 Kernel 前以退出码 1 结束，未打印 Hello World。
---
# Ascend C Hello World 在 WSL2 无卡环境下的 ACL 初始化失败分析

## 1. 构建与运行

本次无卡对照实验在 WSL2（Ubuntu 24.04.3 LTS，x86-64）中进行，未发现 `/dev/davinci*` 设备文件。实验使用 CANN 9.1.0，以 `npu` 模式面向 `dav-2201` 构建 `demo`，检查 ACL 初始化失败时程序能否以非零退出码结束。

```bash
source "$HOME/Ascend/cann/set_env.sh"
work=$(mktemp -d /tmp/hello-world-no-device.XXXXXX)

cmake -S lab/hello_world/src -B "$work/build" \
  -DCMAKE_ASC_RUN_MODE=npu \
  -DCMAKE_ASC_ARCHITECTURES=dav-2201
cmake --build "$work/build" --parallel 4

run_exit=0
timeout 30s "$work/build/demo" || run_exit=$?
printf 'process_exit=%d\n' "$run_exit"
```

当时构建成功，`demo` 在超时前退出。原实验记录保留了以下三行回显。还原命令止于打印退出码，未包含生成第三行的外部检查逻辑。

```text
[HOST][ERROR] aclInit: ret=500000
process_exit=1
negative_case=PASS
```

| 回显 | 来源 |
| --- | --- |
| `[HOST][ERROR] aclInit: ret=500000` | `demo` 的 [`CheckAcl`](../src/hello_world.cpp#L16-L24) 将 `aclInit` 的返回值写到标准错误。 |
| `process_exit=1` | Shell 读取 `timeout` 的退出状态并打印。本次未超时，`timeout` 传回了 `demo` 的退出码 `1`。 |
| `negative_case=PASS` | 外部检查给出的判定。程序报告了 ACL 错误，以非零退出码结束，且没有打印 Hello World，符合失败对照的预期。 |

## 2. 失败分析

`CheckAcl` 打印错误并返回 `false` 后，[`main` 随即执行 `return 1`](../src/hello_world.cpp#L26-L30)。程序在初始化阶段就已退出，尚未调用 `aclrtSetDevice` 选择设备，也未发射 Kernel。现有记录只能将失败定位到 `aclInit`，无法确定缺少板卡是否为返回 `500000` 的直接原因。
