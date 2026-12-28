---
experiment_time: 2026-11-15
last_edit_time: 2026-12-28
description: 记录在无昇腾板卡的 WSL2 环境中运行 NPU 模式的 Ascend C Hello World 时发生的 ACL 初始化错误。
conclusion: demo 构建成功。运行时 aclInit 返回 500000，Host 在发射 Kernel 前以退出码 1 结束，未打印 Hello World。
---
# Ascend C Hello World 在 WSL2 无卡环境下的 ACL 初始化失败分析

## 1. 运行结果

本次无卡对照实验在 WSL2（Ubuntu 24.04.3 LTS，x86-64）中进行，未发现 `/dev/davinci*` 设备文件。使用 CANN 9.1.0，以 `npu` 模式面向 `dav-2201` 成功构建 `demo`。执行时设置了 30 秒超时，程序在超时前退出，未打印 Hello World。

```text
[HOST][ERROR] aclInit: ret=500000
process_exit=1
negative_case=PASS
```

## 2. 失败分析

`500000` 是 `aclInit` 的返回值。根据 [Host 端的错误处理逻辑](../src/hello_world.cpp#L16-L30)，`CheckAcl` 打印错误并返回 `false`，`main` 随即执行 `return 1`，因此进程退出码为 `1`。程序在初始化阶段就已退出，尚未调用 `aclrtSetDevice` 选择设备，也未发射 Kernel。

`negative_case=PASS` 表示本次失败对照符合预期。程序报告了 ACL 错误，以非零退出码结束，且没有 Kernel 输出。现有记录只能将失败定位到 `aclInit`，无法确定缺少板卡是否为返回 `500000` 的直接原因。
