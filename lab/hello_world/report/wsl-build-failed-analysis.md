---
experiment_time: 2026-11-15
last_edit_time: 2026-12-28
description: 记录在无昇腾板卡的 WSL2 环境中运行 NPU 模式的 Ascend C Hello World 时发生的 ACL 初始化错误。
conclusion: demo 构建成功。运行时 aclInit 返回 500000，Host 在发射 Kernel 前以退出码 1 结束，未打印 Hello World。
---
# Ascend C Hello World 在 WSL2 无卡环境下的 ACL 初始化失败分析

本次在没有昇腾板卡的 WSL2 环境中以 `npu` 模式构建并运行 [Hello World](../src/hello_world.cpp)。预期 Host 报告 ACL 错误并以非零退出码结束，且没有 Kernel 打印。实验未预先指定错误码。

## 1. 构建与运行

实验环境为 WSL2（Ubuntu 24.04.3 LTS，x86-64），未发现 `/dev/davinci*` 设备文件。工具链为 CANN 9.1.0 和 CMake 3.28.3，编译目标为 `dav-2201`。

在仓库根目录用 Bash 执行。按 CANN 的实际安装位置调整 `set_env.sh` 路径。

```bash
(
  set -e
  source "$HOME/Ascend/cann/set_env.sh"
  work=$(mktemp -d /tmp/hello-world-no-device.XXXXXX)

  cmake -S lab/hello_world/src -B "$work/build" \
    -DCMAKE_ASC_RUN_MODE=npu \
    -DCMAKE_ASC_ARCHITECTURES=dav-2201
  cmake --build "$work/build" --parallel 4

  run_exit=0
  timeout 30s "$work/build/demo" || run_exit=$?
  printf 'process_exit=%d\n' "$run_exit"
)
```

实验中，`demo` 构建成功，在超时前退出。以下三行来自原实验的运行记录。还原命令止于打印退出码，不包含生成第三行的外部检查逻辑。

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

`aclInit` 返回 `500000` 后，`CheckAcl` 打印错误并返回 `false`，随后 [`main` 执行 `return 1`](../src/hello_world.cpp#L26-L30)。Host 进程在初始化阶段退出，尚未调用 `aclrtSetDevice` 选择设备，也未发射 Kernel。

## 3. 实验结论

在本次无卡环境中，Host 检测到 ACL 初始化失败并以非零退出码结束，符合失败对照的预期。现有记录只能将失败定位到 `aclInit`，无法确定缺少板卡是否为返回 `500000` 的直接原因。
