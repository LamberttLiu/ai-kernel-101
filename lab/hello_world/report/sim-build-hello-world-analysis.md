---
experiment_time: 2026-12-21
last_edit_time: 2026-12-28
description: 在 WSL2 上构建并运行 SIM 模式的 Ascend C Hello World，提取 Device ELF，按仿真指令地址逐条核对机器码。
conclusion: 仿真模型记录了含 8 个逻辑 Block 的 AIV 子任务，Block 0 至 7 各打印一次。按首条 PC 对应代码节起点换算，8 份日志中的 2296 条记录均与内嵌 Device ELF 中的机器码相符，共覆盖 287 个不同位置。
---
# Ascend C Hello World 的 SIM 构建与指令比对

程序打印 Hello World 的同时，仿真模型还会记录每条指令的地址和机器码。本次从构建产物中提取 `hello_world()` 的代码，用这些记录检查模型执行的指令与编译器生成的指令如何对应。

## 0. 实验环境与源码

构建、运行和文件分析均在 WSL2 的 Ubuntu 24.04.4 LTS（x86-64，无昇腾板卡）上完成。使用 CANN 9.1.0、毕昇（clang 15.0.5）、CMake 3.28.3、GNU readelf 2.42 和 CANN 附带的 llvm-objdump（LLVM 15.0.5）。实验工作目录为 `/mnt/e/github/AI-Kernel-101/lab/hello_world/`。下文的 `$HOME` 表示当前用户的主目录，日志中用它代写安装路径的用户目录部分。

本次构建使用以下两个文件：

| 文件                                         | 用途                                             |
| -------------------------------------------- | ------------------------------------------------ |
| [src/hello_world.cpp](../src/hello_world.cpp) | 定义 Kernel 和 Host 程序入口 `main`            |
| [src/CMakeLists.txt](../src/CMakeLists.txt)   | 指定按 ASC 语言编译源码，生成可执行文件 `demo` |

**Kernel 定义**（[第 11–14 行](../src/hello_world.cpp#L11-L14)）。每个逻辑 Block 用 `GetBlockIdx()` 取得自己的编号，用 `GetBlockNum()` 取得 Block 总数，并打印这两个值。

```cpp
__global__ __vector__ void hello_world()
{
    printf("[Block (%ld/%ld)]: Hello World!!!\n", AscendC::GetBlockIdx(), AscendC::GetBlockNum());
}
```

**Host 发射与同步**（[`main` 第 46–50 行](../src/hello_world.cpp#L46-L50)）。`stream` 是 Host 在[第 41–44 行](../src/hello_world.cpp#L41-L44)用 `aclrtCreateStream` 创建的 Stream 句柄。Host 在发射调用返回后打印一行提示，再调用 `aclrtSynchronizeStream` 等待该 Stream 上的任务完成。`CheckAcl` 检查接口的返回值并打印结果。

```cpp
hello_world<<<8, 0, stream>>>();
std::printf("[HOST] Kernel launch call returned; waiting for Stream completion.\n");
if (!CheckAcl(aclrtSynchronizeStream(stream), "aclrtSynchronizeStream")) {
    break;
}
```

发射参数 `8` 指定了 8 个逻辑 Block，因此预期日志中从 `(0/8)` 到 `(7/8)` 各出现一次。

## 1. 构建与运行

### 1.1 配置 SIM 模式

在实验目录执行 [sim-build.sh](../sim-build.sh)。脚本加载 CANN 的环境配置文件 `$HOME/Ascend/cann/set_env.sh`，选择 SIM 模式和 `dav-2201` 目标架构，依次完成配置、构建和运行。

```bash
cd /mnt/e/github/AI-Kernel-101/lab/hello_world
bash sim-build.sh
```

脚本创建 `results/sim-build/`，在这个目录下保存本次实验的原始记录。[脚本第 15–23 行](../sim-build.sh#L15-L23) 用 `tee` 将各阶段的标准输出和错误输出同时显示在终端并写入日志。本节的文件路径都相对于 `results/sim-build/`。

```text
results/sim-build/
├── configure.log          CMake 配置日志
├── build.log              编译和链接命令及其输出
├── run.log                demo 的运行日志
├── build/                 CMake 构建目录
│   ├── CMakeCache.txt     本次配置使用的参数
│   ├── CMakeFiles/        各构建目标的中间文件
│   └── demo               可执行文件
└── runtime/               demo 的工作目录，保存仿真模型生成的任务记录和指令日志
```

**配置。** 脚本用 `cmake --fresh` 生成构建目录。`build/CMakeCache.txt` 第 37、65 行分别记录目标架构和运行模式。

```text
CMAKE_ASC_ARCHITECTURES:STRING=dav-2201
CMAKE_ASC_RUN_MODE:UNINITIALIZED=sim
```

`configure.log` 第 2、5 行给出了毕昇编译器的路径和本次启用的仿真库目录。

```text
-- CMAKE_ASC_COMPILER: $HOME/Ascend/cann-9.1.0/bin/bisheng
-- ASC Simulator enabled: $HOME/Ascend/cann-9.1.0/tools/simulator/dav_2201/lib
```

**编译。** 脚本用 `cmake --build build --verbose --parallel 1` 构建 `demo`。`--verbose` 让 CMake 输出编译和链接命令，脚本将它们保存到 `build.log`。下面两条命令都在 `build/` 中执行，摘录时按参数分行。下文的日志和反汇编摘录也调整了列间空格。

`build.log` 第 15 行将 `hello_world.cpp` 编译为目标文件 `CMakeFiles/demo.dir/hello_world.cpp.o`。`--npu-arch` 指定目标架构，`-MF` 指定编译依赖清单 `hello_world.cpp.o.d`，`-o` 指定目标文件。

```text
$HOME/Ascend/cann-9.1.0/bin/bisheng
    -std=c++17 --npu-arch=dav-2201 --npu-arch=dav-2201
    -MD -MT CMakeFiles/demo.dir/hello_world.cpp.o
    -MF CMakeFiles/demo.dir/hello_world.cpp.o.d
    -o CMakeFiles/demo.dir/hello_world.cpp.o -c --asc-aicore-lang
    /mnt/e/github/AI-Kernel-101/lab/hello_world/src/hello_world.cpp
```

**链接。** `build.log` 第 18 行将目标文件链接成 `demo`。配置日志中的仿真库目录出现在 `-rpath` 和 `-L` 两个选项中。

```text
$HOME/Ascend/cann-9.1.0/bin/bisheng
    --npu-arch=dav-2201 CMakeFiles/demo.dir/hello_world.cpp.o -o demo
    -Wl,-rpath,$HOME/Ascend/cann-9.1.0/tools/simulator/dav_2201/lib
    -Wl,-L$HOME/Ascend/cann-9.1.0/tools/simulator/dav_2201/lib
    -Wl,--disable-new-dtags -lruntime_camodel -lnpu_drv_camodel
```

`-L` 指定链接时到哪里查找库，`-rpath` 将程序启动时查找共享库的路径写入 `demo`。最后两个 `-l` 选项指定了 `runtime_camodel` 和 `npu_drv_camodel`。`build.log` 第 20 行记录了构建结果。

```text
[100%] Built target demo
```

### 1.2 模型启动与 Kernel 输出

[脚本第 22–23 行](../sim-build.sh#L22-L23) 创建 `runtime/`，进入该目录执行 `../build/demo`，将运行日志写到上一级的 `run.log`。下面的摘录在左侧标出原始行号。

`run.log` 第 1、35–36、39、44 行记录了 Host 初始化、仿真模型启动和 Device 选择的结果。

```text
 1   [HOST][OK] aclInit: ret=0
35   >>>> " PEM MODEL "
36   >>>> Total no. of 1 chip(s) Model Init Success!
39   [INFO] Model Start Time: 2026-12-21 17:01:57
44   [HOST][OK] aclrtSetDevice: ret=0
```

`run.log` 第 47–58 行从创建 Stream 开始，包含源码中的发射返回提示、同步结果和 Kernel 打印的 8 行正文。

```text
47   [HOST][OK] aclrtCreateStream: ret=0
48   [HOST] Kernel launch call returned; waiting for Stream completion.
49   [AIV Block 0/8] [AIV Block 1/8] [AIV Block 2/8] [AIV Block 3/8] [AIV Block 4/8] [AIV Block 5/8] [AIV Block 6/8] [AIV Block 7/8] [HOST][OK] aclrtSynchronizeStream: ret=0
50   [HOST][OK] aclrtDestroyStream: ret=0
51   [Block (0/8)]: Hello World!!!
52   [Block (1/8)]: Hello World!!!
53   [Block (2/8)]: Hello World!!!
54   [Block (3/8)]: Hello World!!!
55   [Block (4/8)]: Hello World!!!
56   [Block (5/8)]: Hello World!!!
57   [Block (6/8)]: Hello World!!!
58   [Block (7/8)]: Hello World!!!
```

第 49 行的 8 个 `[AIV Block i/8]` 前缀与 `aclrtSynchronizeStream: ret=0` 出现在同一行，其中 `i` 是 Block 编号。第 51–58 行的正文从 `(0/8)` 到 `(7/8)` 各出现一次，与发射参数 `8` 一致。

`run.log` 第 59–64 行记录了模型停止和 Host 清理资源的结果。`Model RUN TIME` 和 `Total tick` 是此次仿真的统计值。

```text
59   [INFO] Model Stop Time: 2026-12-21 17:02:02
60   Model RUN TIME: 5231.31 ms
61   [INFO] Total tick: 12508
62   [INFO] Model stopped successfully.
63   [HOST][OK] aclrtResetDevice: ret=0
64   [HOST][OK] aclFinalize: ret=0
```

## 2. 从 Host 程序提取 Device ELF

第 1 节中，毕昇按 `dav-2201` 目标架构编译了 Kernel，生成的 `demo` 却能在 x86-64 的 WSL2 上运行。为了弄清这两种架构的代码如何放在同一个文件里，先检查 `demo` 的文件头和动态依赖，再从节表中找到内嵌的 ELF，最后定位 `hello_world()` 的机器码。

在实验目录中进入 `results/`，新建 `sim-build-extra/` 保存分析结果。后续命令都在 `lab/hello_world/results/` 中执行。

```bash
cd results
mkdir -p sim-build-extra
```

### 2.1 仿真库与动态依赖

先用 `readelf -h` 读取第 1.1 节中链接前后的两个 ELF 文件头，将结果保存到 `sim-build-extra/headers.log`。

```bash
readelf -h sim-build/build/CMakeFiles/demo.dir/hello_world.cpp.o \
  sim-build/build/demo > sim-build-extra/headers.log
```

`headers.log` 第 10–11 行对应目标文件 `hello_world.cpp.o`，第 32–33 行对应可执行文件 `demo`。两者的 `Machine` 都是 Host 的 x86-64 架构。

```text
Type:                              REL (Relocatable file)
Machine:                           Advanced Micro Devices X86-64
Type:                              DYN (Position-Independent Executable file)
Machine:                           Advanced Micro Devices X86-64
```

再用 `readelf -Wd` 读取 `demo` 的动态段，将共享库搜索路径和直接依赖等信息保存到 `sim-build-extra/dynamic.log`。

```bash
readelf -Wd sim-build/build/demo > sim-build-extra/dynamic.log
```

`dynamic.log` 第 4–6、9–10 行列出了搜索路径、仿真库和运行时（runtime）相关的依赖。

```text
0x000000000000000f (RPATH)              Library rpath: [$HOME/Ascend/cann-9.1.0/tools/simulator/dav_2201/lib]
0x0000000000000001 (NEEDED)             Shared library: [libruntime_camodel.so]
0x0000000000000001 (NEEDED)             Shared library: [libnpu_drv_camodel.so]
0x0000000000000001 (NEEDED)             Shared library: [libascendcl.so]
0x0000000000000001 (NEEDED)             Shared library: [libruntime.so]
```

`RPATH` 与配置日志中的仿真库目录一致。`NEEDED` 中的 `libruntime_camodel.so` 和 `libnpu_drv_camodel.so` 对应链接命令中的两个 `-l` 选项。

**小结。** `demo` 是由 x86-64 CPU 执行的 Host 程序，直接依赖两份仿真库。外层 ELF 文件头的 `Machine` 字段说明了 Host 的架构，但看不出为 `dav-2201` 编译的代码存放在哪里。接下来对照链接前后的节表，查找这部分内容。

### 2.2 链接前后的二进制

用 `readelf -WS` 读取 `hello_world.cpp.o` 和 `demo` 的节表，保存到 `sim-build-extra/sections.log`。

```bash
readelf -WS sim-build/build/CMakeFiles/demo.dir/hello_world.cpp.o \
  sim-build/build/demo > sim-build-extra/sections.log
```

沿用编译选项 `--asc-aicore-lang` 中的 `aicore`，在两份节表中都能找到 `.aicore_binary`。下面摘录 `sections.log` 第 6 行的表头、第 10 行的目标文件条目和第 67 行的可执行文件条目。

```text
[Nr] Name              Type            Address          Off    Size   ES Flg Lk Inf Al
[ 3] .aicore_binary    PROGBITS        0000000000000000 000660 001bf0 00  WA  0   0  8
[27] .aicore_binary    PROGBITS        000000000003d888 03a888 001bf0 00  WA  0   0  8
```

`Off` 是文件偏移，`Size` 是节长，两列均用十六进制表示。链接后，`.aicore_binary` 的文件偏移从 `0x660` 变为 `0x3a888`，长度均为 `0x1bf0` 字节。

用 GNU `dd` 从两个文件中分别提取这个节。`if` 指定输入文件，`of` 指定输出文件。目标文件中的内容保存为 `sim-build-extra/obj.bin`，可执行文件中的内容保存为 `sim-build-extra/demo.bin`。`iflag=skip_bytes,count_bytes` 让 `skip` 和 `count` 按字节计数，Bash 的 `$((…))` 把上面的十六进制数换算成十进制参数。

```bash
dd if=sim-build/build/CMakeFiles/demo.dir/hello_world.cpp.o \
  of=sim-build-extra/obj.bin iflag=skip_bytes,count_bytes \
  skip=$((0x660)) count=$((0x1bf0)) status=none
dd if=sim-build/build/demo of=sim-build-extra/demo.bin \
  iflag=skip_bytes,count_bytes skip=$((0x3a888)) count=$((0x1bf0)) status=none
```

用 `wc -c` 核对长度，`cmp` 逐字节比较两份文件，最后用 `od` 读取 `obj.bin` 的前 4 字节。只有 `cmp` 返回 0 时才会打印 `cmp: identical`。

```bash
wc -c sim-build-extra/obj.bin sim-build-extra/demo.bin
cmp sim-build-extra/obj.bin sim-build-extra/demo.bin && echo 'cmp: identical'
od -An -tx1 -N4 sim-build-extra/obj.bin
```

```text
 7152 sim-build-extra/obj.bin
 7152 sim-build-extra/demo.bin
14304 total
cmp: identical
 7f 45 4c 46
```

`cmp: identical` 表明两份文件逐字节一致。开头的 `7f 45 4c 46` 是 ELF 魔数。

**小结。** 目标文件的 `.aicore_binary` 节里已经嵌入了一份 ELF。链接后，这个节在 `demo` 中的位置变了，7152 字节的内容完整保留。两份提取结果相同，下一步只需查看 `obj.bin` 的符号表和节表，就能定位 `hello_world()` 的代码。

### 2.3 定位 Kernel 的代码节

先读 `obj.bin` 的文件头，将结果保存到 `sim-build-extra/inner-header.log`。

```bash
readelf -h sim-build-extra/obj.bin > sim-build-extra/inner-header.log
```

`inner-header.log` 第 4、8–9 行给出字节序、文件类型和机器类型。

```text
Data:                              2's complement, little endian
Type:                              EXEC (Executable file)
Machine:                           <unknown>: 0x1029
```

内嵌文件是小端序的 `EXEC`。GNU readelf 2.42 将 `Machine` 显示为 `<unknown>: 0x1029`。本次构建的目标架构 `dav-2201` 来自第 1.1 节的编译命令。

用 `readelf -WsC` 读取符号表并还原 C++ 函数名，将结果保存到 `sim-build-extra/inner-symbols.log`。按源码中的 Kernel 名 `hello_world` 定位函数。

```bash
readelf -WsC sim-build-extra/obj.bin > sim-build-extra/inner-symbols.log
```

`inner-symbols.log` 第 3、41 行给出了表头和函数条目。

```text
Num:    Value          Size Type    Bind   Vis      Ndx Name
 37: 0000000000000000  2160 FUNC    GLOBAL DEFAULT    1 hello_world()
```

`hello_world()` 的 `Value` 为 0，`Size` 为 2160 字节。`Ndx` 为 1，表示函数位于第 1 号节。用 `readelf -WS` 读取内嵌文件的节表，保存到 `sim-build-extra/inner-sections.log`，据此查找第 1 号节在文件中的位置。

```bash
readelf -WS sim-build-extra/obj.bin > sim-build-extra/inner-sections.log
```

`inner-sections.log` 第 4、6、15 行依次是表头、第 1 号节和带有 Kernel 名的 Ascend 元数据节。

```text
[Nr] Name                          Type            Address          Off    Size   ES Flg Lk Inf Al
[ 1] .text                         PROGBITS        0000000000000000 0000e8 000870 00  AX  0   0  4
[10] .ascend.meta._Z11hello_worldv NOTE            0000000000000000 0011e8 000018 00      0   0  4
```

第 1 号节是 Device ELF 的代码节 `.text`。它与 `hello_world()` 的起始地址均为 0，节长 `0x870` 恰好等于函数大小 2160 字节。因此，`hello_world()` 占满了整个 `.text` 节。

**小结。** 从 `demo` 的 `.aicore_binary` 节提取出的 7152 字节是完整的 Device ELF。其中，`hello_world()` 的机器码从内层 ELF 的文件偏移 `0xe8` 开始，共 2160 字节。第 3 节回到外层 `demo`，追踪 Host 如何提交这个 Kernel。第 4 节再把仿真日志中的每条指令与这段机器码逐一比对。

## 3. Host 如何提交 Kernel

第 2 节从 `demo` 中提取了 Device ELF，找到了打印 Hello World 的代码。本节回到外层的 x86-64 程序，追踪 `main` 中这一行发射语句。

```cpp
hello_world<<<8, 0, stream>>>();
```

从 Host 看，这行代码要完成两件事。先在已装载的 Device 二进制中找到 `hello_world()`，取得代表这个 Kernel 的句柄。再把句柄和 Block 数 `8` 等参数交给运行时。下面从 `main` 的调用点逐步核对这两个动作。

### 3.1 从发射语句找到调用目标

**区分两个同名函数。** 用 `readelf` 读取 Host 目标文件的符号表。下文命令仍在 `lab/hello_world/results/` 中执行。

```bash
readelf -W -s -C sim-build/build/CMakeFiles/demo.dir/hello_world.cpp.o \
  > sim-build-extra/symbols.log
```

`symbols.log` 第 3、46、61–62 行给出了三个 Host 函数在 `.text` 中的位置。

```text
Num:    Value          Size Type    Bind   Vis      Ndx Name
 42: 00000000000001d0   259 FUNC    LOCAL  HIDDEN     1 __cce_rtKernelEagerLaunch
 57: 0000000000000320    54 FUNC    GLOBAL DEFAULT    1 hello_world
 58: 0000000000000360   644 FUNC    GLOBAL DEFAULT    1 main
```

这里的 `hello_world` 只有 54 字节。第 2.3 节的 `hello_world()` 有 2160 字节。虽然两张符号表中它们的 `Ndx` 都是 1，但这个编号只在各自的 ELF 内有效。

| 所查文件 | 第 1 号节 | 对应代码 |
| --- | --- | --- |
| 外层 `hello_world.cpp.o` | Host 的 `.text` | 从节内偏移 `0x320` 开始的 54 字节，供 x86-64 使用 |
| 内层 `obj.bin` | Device 的 `.text` | 从节内偏移 `0` 开始的 2160 字节，供仿真模型执行 |

**定位发射语句。** 用 CANN 附带的 `llvm-objdump` 反汇编外层目标文件。`-d` 显示指令，`-r` 在指令下方列出重定位记录，`-C` 还原 C++ 符号名，`--no-show-raw-insn` 隐去机器码字节。

```bash
"$HOME/Ascend/cann-9.1.0/bin/llvm-objdump" -d -r -C --no-show-raw-insn \
  sim-build/build/CMakeFiles/demo.dir/hello_world.cpp.o \
  > sim-build-extra/object-disasm.log
```

源码中，发射语句位于创建 Stream 和同步 Stream 之间。在 `object-disasm.log` 的 `<main>` 下，先用这两个接口定位，再看中间的 `hello_world` 和常数 `8`。以下摘自第 255、289–290、304–305、307、310–311、317–318 行，省略了其他参数准备、打印和错误处理指令。

```text
0000000000000360 <main>:
             3c4:   callq  0x3c9
00000000000003c5:   R_X86_64_PLT32   aclrtCreateStream-0x4

             3f5:   leaq   (%rip), %rdi # 0x3fc
00000000000003f8:   R_X86_64_PC32    hello_world-0x4
             400:   movl   $8, %esi
             40d:   callq  0x412
000000000000040e:   R_X86_64_PLT32   __cce_rtKernelEagerLaunch-0x4

             422:   callq  0x427
0000000000000423:   R_X86_64_PLT32   aclrtSynchronizeStream-0x4
```

先读中间的三条指令。带 `R_X86_64_` 的行是给链接器的重定位记录，和上一条指令配对读。这里采用 AT&T 语法，源操作数写在前面，目的操作数写在后面。按本次 Linux x86-64 的调用约定，前两个参数分别放在 `%rdi` 和 `%rsi` 中。这里第二个参数只用到 `%rsi` 的低 32 位，写作 `%esi`。

| 指令位置 | 操作 | 对这次发射的含义 |
| --- | --- | --- |
| `0x3f5` | `leaq` 计算地址，`0x3f8` 的记录指定符号 `hello_world` | 把 **Host 函数的地址** 放进 `%rdi`，此时没有调用它 |
| `0x400` | `movl` 把立即数 `$8` 写进 `%esi` | 准备第二个参数，即 Block 数 `8` |
| `0x40d` | `callq` 发起调用，`0x40e` 的记录指定符号 `__cce_rtKernelEagerLaunch` | 控制权转到 **Host 发射封装函数** |

只保留这两个参数，可以把上面三条指令读成一行伪代码。其余参数包括 Stream，均在这里省略。

```cpp
__cce_rtKernelEagerLaunch(&hello_world, 8 /* 省略其余参数 */);
```

### 3.2 对照链接后的调用地址

目标文件里 `callq` 的位移还没填，反汇编器按零位移算出了下一条指令的地址 `0x412`。链接器填好位移后，就能直接读出调用目标。以下命令可复查 `sim-build-extra/host-disasm.log` 中的指令。

```bash
"$HOME/Ascend/cann-9.1.0/bin/llvm-objdump" -d -C --no-show-raw-insn \
  sim-build/build/demo
```

摘录 `host-disasm.log` 第 270、288、324、326、329 行。左列现在是 `demo` 中的链接地址。

```text
000000000001faf0 <hello_world>:
000000000001fb30 <main>:
           1fbc5:   leaq   -220(%rip), %rdi  # 0x1faf0
           1fbd0:   movl   $8, %esi
           1fbdd:   callq  0x1f9a0
```

`leaq` 算出的 `0x1faf0` 正好是 Host 函数 `hello_world` 的入口。`callq` 的目标则是 `0x1f9a0`。用第 3.1 节符号表里的位置核对，封装函数在 `main` 前面 `0x190` 字节，链接后这段距离保持不变。

```text
目标文件中    main - __cce_rtKernelEagerLaunch = 0x360 - 0x1d0 = 0x190
可执行文件中  main - callq 的目标              = 0x1fb30 - 0x1f9a0 = 0x190
```

> [!TIP] 为什么链接前显示 0x412，重定位位置却是 0x40e？
> 
> 这和[链接与重定位实验](../../compile_link_load/report/03_link_and_relocation.md)中的 `call add_bias` 相同。这里的 `callq` 占 5 字节。第一个字节在 `0x40d`，后面 4 字节从 `0x40e` 开始，留给链接器填写相对位移。CPU 用下一条指令的地址加上位移，得到调用目标。
> 
> - 链接前，位移暂为 0，反汇编器显示 `0x40d + 5 + 0 = 0x412`
> - 链接后，位移为 `-0x242`，目标是 `0x1fbdd + 5 - 0x242 = 0x1f9a0`。
> 
> 重定位记录中的 `-0x4` 用来补偿位移字段起点到下一条指令之间的 4 字节。这里调用的仍是函数入口。

### 3.3 从 Block 数追到提交接口

回到 `object-disasm.log`，按函数名找到 `__cce_rtKernelEagerLaunch`。以下摘自第 129、135、145–153、171–172、178–179 行，保留查找 Kernel、检查返回值和提交任务的相关指令。

```text
00000000000001d0 <__cce_rtKernelEagerLaunch>:
             1e0:   movl   %esi, -12(%rbp)

             207:   movq   (%rip), %rdi  # 0x20e
000000000000020a:   R_X86_64_PC32    .bss-0x4
             20e:   movq   16(%rbp), %rsi
             212:   leaq   -64(%rbp), %rdx
             216:   callq  0x21b
0000000000000217:   R_X86_64_PLT32   AscendGetFuncFromBinary-0x4
             21b:   movl   %eax, -68(%rbp)
             21e:   cmpl   $0, -68(%rbp)
             222:   je     0x25e

             25e:   movq   -64(%rbp), %rdi
             262:   movl   -12(%rbp), %esi
             277:   callq  0x27c
0000000000000278:   R_X86_64_PLT32   AscendLaunchKernelWithHostArgs-0x4
```

先只跟踪 `8`。这里的 `-12(%rbp)` 表示函数栈上的一个存储位置。`0x1e0` 把 `%esi` 中的 `8` 存进去，`0x262` 又从同一位置把它读回 `%esi`。因此，执行到 `0x277` 时，提交接口的第二个参数仍是 `8`。

再看提交接口的第一个参数。它来自另一个栈位置 `-64(%rbp)`。

1. **查找 Kernel。** `0x212` 用 `leaq` 取这个位置的地址，交给 `AscendGetFuncFromBinary` 写入查找结果。
2. **检查返回值。** `0x21b` 保存 `%eax` 中的返回值，`cmpl` 将它与 0 比较。相等时，`je` 跳到 `0x25e`。非零时走错误处理分支，原日志第 170 行的 `jmp 0x2cd` 跳过提交。
3. **提交 Kernel。** `0x25e` 用 `movq` 读出该位置保存的函数句柄，放入 `%rdi`。随后恢复 Block 数，调用 `AscendLaunchKernelWithHostArgs`。

两次调用虽然都用 `%rdi` 和 `%esi` 传参，第一个参数的含义已经发生了变化。

| 调用位置 | 调用目标 | 第一个参数 | 第二个参数 |
| --- | --- | --- | --- |
| `main` 的 `0x40d` | `__cce_rtKernelEagerLaunch` | Host 函数 `hello_world` 的地址 | `8` |
| 封装函数的 `0x277` | `AscendLaunchKernelWithHostArgs` | 运行时查到的 Kernel 函数句柄 | `8` |

> [!TIP] 查找 Kernel 时，函数名从哪里传入？
> 
> 在第 3.1 节省略的参数准备指令中，`main` 还单独传入了函数名。以下摘自 `object-disasm.log` 第 301–303、147 行，前一组在 `main` 中，最后一行在封装函数中。
> ```text
>              3ea:   leaq   (%rip), %rax  # 0x3f1
> 00000000000003ed:   R_X86_64_PC32    .L__unnamed_1-0x4
>              3f1:   movq   %rax, (%rsp)
> 
>              20e:   movq   16(%rbp), %rsi
> ```
> 
> `symbols.log` 第 23 行和 `sections.log` 第 15 行显示，`.L__unnamed_1` 位于第 8 号节 `.rodata.str1.1` 内的 `0x10a` 处。事后在 Windows 上从目标文件偏移 `0x2278 + 0x10a = 0x2382` 读取 17 字节，得到字符串 `_Z11hello_worldv` 和结尾的零字节。可在 WSL 中复核。
> 
> ```bash
> od -An -tc -j $((0x2278 + 0x10a)) -N 17 sim-build/build/CMakeFiles/demo.dir/hello_world.cpp.o
> ```
> 
> `main` 把这个字符串的地址放到栈上。调用时压入返回地址，封装函数又保存了旧的 `%rbp`，各占 8 字节。因此 `0x20e` 从 `16(%rbp)` 取回这个地址，作为 `AscendGetFuncFromBinary` 的第二个参数。这里传入的名字和第 2.3 节元数据节名中的 `_Z11hello_worldv` 一致。

### 3.4 二进制的注册路径

第 3.3 节中，`0x207` 从 `.bss` 起点读取 `AscendGetFuncFromBinary` 的第一个参数。`symbols.log` 第 3、11、19 行显示，这里存放的是 `binHandle`。它标识整份 Device 二进制，查找得到的函数句柄则标识其中一个 Kernel。

```text
Num:    Value          Size Type    Bind   Vis      Ndx Name
  7: 0000000000000000     8 OBJECT  LOCAL  DEFAULT    7 binHandle
 15: 0000000000000000     0 SECTION LOCAL  DEFAULT    7 .bss
```

按调用方向排列 `object-disasm.log` 中的三组指令，分别摘自第 474、476–477 行，第 86、101–104 行和第 6、30–31 行。

```text
0000000000000610 <cceModuleCtor>:
             617:   jmp    0x61c
0000000000000618:   R_X86_64_PLT32   __cce_rtLinkedDevBinaryEagerRegister-0x4

0000000000000140 <__cce_rtLinkedDevBinaryEagerRegister>:
             175:   leaq   (%rip), %rdx  # 0x17c
0000000000000178:   R_X86_64_PC32    .bss-0x4
             17c:   callq  0x181
000000000000017d:   R_X86_64_PLT32   BishengDevBinaryEagerRegister-0x4

0000000000000000 <BishengDevBinaryEagerRegister>:
              67:   callq  0x6c
0000000000000068:   R_X86_64_PLT32   aclrtBinaryLoadFromData-0x4
```

模块构造函数 `cceModuleCtor` 跳到注册函数。首次注册时，`0x175` 用 `leaq` 取得 `binHandle` 的地址，让装载接口有地方写入句柄。随后 `BishengDevBinaryEagerRegister` 调用 `aclrtBinaryLoadFromData`。到发射阶段，`0x207` 用 `movq` 从同一位置读出句柄，交给 `AscendGetFuncFromBinary`。

> 核对程序初始化入口和两处访问的地址

> 以下为事后在 Windows 上读取留存 ELF 和日志的结果。可在 WSL 中用以下命令复核 `demo` 的节表和动态重定位表。
> 
> ```bash
> readelf -W -S sim-build/build/demo | grep '\.init_array'
> readelf -W -r sim-build/build/demo | grep '000000000003bd80'
> ```
> 
> - `sections.log` 第 61 行显示，`.init_array` 从 `0x3bd78` 开始，长度为 `0x18` 字节。第二个 8 字节表项位于 `0x3bd80`。它的相对重定位加数为 `0x1fde0`，即装载后在程序基址上加 `0x1fde0` 得到初始化函数地址。
> - `host-disasm.log` 第 440–441 行中，`0x1fde0` 开始的两条指令与目标文件的 `cceModuleCtor` 对应。第 162 行的 `leaq` 取地址 `0x3f768`，第 197 行的 `movq` 从 `0x3f768` 读值，确认注册和查找使用同一处存储。


按程序顺序，初始化阶段装载 Device 二进制，`main` 发射时从这份二进制中查找 Kernel，再用查到的函数句柄和 Block 数提交任务。以上是 Host 文件中能读出的调用关系。要核对仿真模型实际记录了哪些 Device 指令，还需要回到第 2.3 节提取的 `obj.bin` 和运行时生成的指令日志。

## 4. 仿真任务与指令比对

### 4.1 从任务记录找到指令日志

第 1.2 节中，`demo` 在 `sim-build/runtime/` 下运行。仿真模型在这里生成了两类文件，`profile_*.toml` 记录任务及其分配情况，`*.dump` 保存各仿真核的转储数据。

**核对子任务和逻辑 Block。** `sim-build/runtime/profile_subtask_log0.toml` 按子任务记录类型和 Block 数。第 1、7–8 行给出了本次子任务的名称、类型和规模。

```text
[network.stream2.task0.subtask0.thread0]
type = "AIV"
block_dim = 8
```

`type = "AIV"` 与 `run.log` 中的 `[AIV Block i/8]` 前缀对应，`block_dim = 8` 与源码中的发射参数一致。模型在 `sim-build/runtime/profile_aiv_log0.toml` 中逐个记录 AIV 任务的 Block。第 1–7 行的记录名在同一子任务下多了 `.block0`。

```text
[network.stream2.task0.subtask0.thread0.block0]
stream_id = 2
task_id = 0
subtask_id = 0
thread_id = 0
block_id = 0
core_id = 0
```

这份文件的第 6、17、28、39、50、61、72、83 行依次给出 `block_id` 为 0 至 7。`block_id` 标识逻辑 Block，模型用另一个字段 `core_id` 记录仿真核编号。

**定位指令日志。** 在 `sim-build/runtime/` 下，`core0.cubecore0.ccu_log.dump` 和 `core0.veccore0.ccu_log.dump` 这两个文件名的前两段标识仿真核。按剩余部分统计，该目录下共 360 份转储文件。

| 文件名后缀                | 文件数 |
| ------------------------- | -----: |
| `ccu_log.dump`          |     72 |
| `dcache_log.dump`       |     72 |
| `ifu.icache_log.dump`   |     72 |
| `instr_log.dump`        |     72 |
| `instr_popped_log.dump` |     72 |

逐条比对使用记录指令地址和机器码的 `*.instr_log.dump`。其中 8 份非空，分布在 `core0` 至 `core3` 的 `veccore0` 和 `veccore1`。第 4.3 节的比对结果逐一列出了这 8 份文件。

### 4.2 从指令地址换算文件偏移

取第一份非空指令日志 `sim-build/runtime/core0.veccore0.instr_log.dump` 作为样本。第 1–2 行记录了程序计数器（PC）、机器码（`Binary`）和指令名。

```text
[info] [00000824] (PC: 0x1154a000) SCALAR   : (Binary: 0x073a7fc0) MOV_XD_IMM  XD:X29=0x7fc0, IMM:0x7fc0,
[info] [00000825] (PC: 0x1154a004) SCALAR   : (Binary: 0x077b0010) MOVK  XD:X29=0x107fc0, IMM:0x10, UIMM:0x1,
```

8 份非空日志的第 1 行都有相同的起始 PC `0x1154a000`。样本的前两条指令地址相差 4 字节，再看同一文件第 284–285 行。

```text
[info] [00012104] (PC: 0x1154a86c) FC       : (Binary: 0x41600000) END
[info] [00012135] (PC: 0x1154a850) SCALAR   : (Binary: 0x09c41191) STP_XI_XJ_XN  dtype:B64, XI:X2=0xa0, XJ:X3=0x2, XN:X1=0x113b97e8, IMM:0x8,
```

`0x1154a86c` 出现在更小的地址 `0x1154a850` 之前。日志中的地址并不总是递增，因此每条记录都要根据它自己的 PC 定位代码，再与这一行的 `Binary` 比较。

**用前两条指令检查地址换算。** 第 2.3 节的节表显示，SIM 的 Device ELF（`obj.bin`）中 `.text` 从文件偏移 `0xe8` 开始，长度为 `0x870` 字节。用 `od` 的 `-j` 指定起始偏移，`-N` 指定读取长度。先从起点读 16 字节，按本地 x86-64 的小端序展示四个 32 位字。

```bash
od -Ax -tx4 -j $((0xe8)) -N 16 sim-build-extra/obj.bin
```

```text
0000e8 073a7fc0 077b0010 029e3880 003bd781
0000f8
```

第一个字 `0x073a7fc0` 与样本第一条指令的 `Binary` 相同。据此先假设首条 PC `0x1154a000` 对应 `.text + 0`。第二条指令的 PC 为 `0x1154a004`，减去首条 PC 得到节内偏移，再加代码节在文件中的起始偏移。

```text
节内偏移 = 0x1154a004 - 0x1154a000 = 0x4
文件偏移 = 0xe8 + 0x4 = 0xec
```

单独读取这个位置的 4 字节，检查换算结果。

```bash
od -Ax -tx4 -j $((0xec)) -N 4 sim-build-extra/obj.bin
```

```text
0000ec 077b0010
0000f0
```

`0x077b0010` 与第二条指令的 `Binary` 一致。下面把同一假设应用到全部非空日志，按 `0xe8 + (PC - 0x1154a000)` 逐条定位。

### 4.3 逐条比对机器码

用 Python 逐条比对 8 份非空日志。`python3 -` 从标准输入读取脚本，`<<'PY'` 和末尾的 `PY` 标出脚本范围。`tee` 将比对结果同时显示在终端并保存到 `sim-build-extra/trace-check.log`。

- `trace_dir` 是仿真日志目录。`code` 是从 `obj.bin` 的 `0xe8` 处取出的 `0x870` 字节代码，`start_pc` 是 8 份日志共同的起始 PC。
- `path` 是当前日志路径，`lines` 是这份日志的全部记录。对每条记录 `line`，分别从 `PC` 和 `Binary` 字段读出地址 `pc` 和机器码 `binary`。
- `offset` 是 `pc` 相对 `start_pc` 的字节偏移。`code` 已经从代码节起点开始，直接用 `offset` 取 4 字节。`assert` 检查偏移是否按 4 字节对齐、读取是否在节内。
- `matches` 统计当前文件的匹配数，集合 `distinct_offsets` 汇总所有文件中出现过的不同偏移。

```bash
python3 - <<'PY' | tee sim-build-extra/trace-check.log
from pathlib import Path
import re

trace_dir = Path("sim-build/runtime")
code = Path("sim-build-extra/obj.bin").read_bytes()[0xe8:0xe8 + 0x870]
start_pc = 0x1154a000
distinct_offsets = set()

for path in sorted(trace_dir.glob("*.instr_log.dump")):
    if path.stat().st_size == 0:
        continue
    lines = path.read_text().splitlines()
    matches = 0
    for line in lines:
        pc, binary = re.search(r"PC: (0x[0-9a-fA-F]+).*?Binary: (0x[0-9a-fA-F]+)", line).groups()
        offset = int(pc, 16) - start_pc
        assert 0 <= offset <= len(code) - 4 and offset % 4 == 0
        distinct_offsets.add(offset)
        if int.from_bytes(code[offset:offset + 4], "little") == int(binary, 16):
            matches += 1
    print(path.name, len(lines), matches)
print("distinct offsets", len(distinct_offsets), "of", len(code) // 4)
PY
```

`sim-build-extra/trace-check.log` 全文如下。前 8 行的三列依次为文件名、记录数和匹配数，最后一行统计所有日志合计覆盖的代码位置。

```text
core0.veccore0.instr_log.dump 287 287
core0.veccore1.instr_log.dump 287 287
core1.veccore0.instr_log.dump 287 287
core1.veccore1.instr_log.dump 287 287
core2.veccore0.instr_log.dump 287 287
core2.veccore1.instr_log.dump 287 287
core3.veccore0.instr_log.dump 287 287
core3.veccore1.instr_log.dump 287 287
distinct offsets 287 of 540
```

每份日志有 287 条记录，共 `8 × 287 = 2296` 条，全部匹配。`.text` 共含 `0x870 / 4 = 540` 个四字节位置。不同日志中相同的偏移只计一次，合计覆盖其中 287 个位置。

## 5. 实验结论与文件位置

### 实验结论

- **本次 SIM 仿真执行的指令与编译器生成的 Device 机器码逐条一致。** 与 CPU 模式“用多进程跑本机 x86-64 代码”不同，SIM 模式走真机**同款异构发射接口**，由软件仿真器 `camodel` 在**主机上逐条模拟执行真实的 NPU 机器码**。将 8 份非空日志共同的首条 PC `0x1154a000` 对应到 `hello_world()` 的代码起点后，按每条记录的 PC 计算文件偏移。8 份日志各有 287 条记录，合计 2296 条，全部与 Device ELF 中相应位置的 4 字节机器码匹配。
- **这 2296 条记录覆盖了 540 个四字节位置中的 287 个。** `hello_world()` 占满 2160 字节的 `.text` 节，共有 `2160 ÷ 4 = 540` 个位置。多份日志中出现的相同指令地址只计一次。
- **Host 程序完整保留了 Device ELF，并通过运行时装载二进制、查找和发射 Kernel。** 从目标文件和 `demo` 中提取的两份 Device ELF 均为 7152 字节，逐字节一致。Host 反汇编显示，注册路径调用 `aclrtBinaryLoadFromData`，发射路径依次调用 `AscendGetFuncFromBinary` 和 `AscendLaunchKernelWithHostArgs`。
- **仿真模型将这次发射记录为一个包含 8 个逻辑 Block 的 AIV 子任务。** `demo` 链接了 `libruntime_camodel.so` 和 `libnpu_drv_camodel.so` 两个仿真库。模型记录的 `block_dim = 8` 与发射参数一致，`block_id` 从 0 到 7。每个 Block 打印一次，`aclrtSynchronizeStream` 返回 0。

### 文件位置

```text
lab/hello_world/
├── sim-build.sh                             配置、构建与运行脚本
├── src/
│   ├── CMakeLists.txt
│   └── hello_world.cpp
└── results/
    ├── sim-build/                           原始实验记录
    │   ├── configure.log、build.log         配置与构建日志
    │   ├── run.log                          模型启停、Stream 同步与 Block 打印
    │   ├── build/
    │   │   ├── demo                         Host 可执行文件
    │   │   └── CMakeFiles/demo.dir/
    │   │       └── hello_world.cpp.o        Host 目标文件
    │   └── runtime/
    │       ├── profile_subtask_log0.toml    子任务类型与 Block 数量
    │       ├── profile_aiv_log0.toml        Block 编号与仿真核编号
    │       └── *.instr_log.dump             各仿真核记录的指令地址和机器码
    └── sim-build-extra/                     事后分析结果
        ├── object-disasm.log                Host 反汇编与重定位记录
        ├── host-disasm.log                  链接后 demo 的反汇编
        ├── symbols.log                      Host 目标文件的符号表
        ├── sections.log                     链接前后的节表
        ├── obj.bin、demo.bin                链接前后提取的 Device ELF
        ├── inner-*.log                      Device ELF 的文件头、节表和符号表
        └── trace-check.log                  逐条比对机器码的结果
```

`results/` 仅保存在本地。
