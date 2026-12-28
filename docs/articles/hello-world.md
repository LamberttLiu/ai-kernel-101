---
series: AI Kernel 101：从 Hello World 到 FlashAttention
article_id: 01-hello-world
title: 一个 Hello World，究竟是怎样运行在昇腾 NPU 上的？
aliases:
  - 从一句 Hello World 开始，拆解昇腾 NPU 的编译与执行过程
  - 没有昇腾 NPU，能跑通一个 Kernel 程序吗？
writing_status: 初稿完成，配图已完成，待发布审核
publication_status: 未发布
to_do_list:
  - 完成最后一次文字校对，精简重复表述。
  - 检查移动端插图、公式、代码的可读性。
  - 完成目标平台的排版、链接及隐私检查。
start_time: 2026-11-01
last_edit_time: 2026-12-28
description: 从无卡电脑和云端真机上相同的八行打印出发，在 AArch64 程序中找到 Device ELF，沿着 Host 的发射与同步调用，辨认 CPU、SIM 和 NPU 各自执行的代码机制。
---

> 没有昇腾 NPU 的电脑，也能打印出和真机一样的 Hello World。但相同的输出，意味着执行了相同的机器指令吗？本文从一个最简单的 Ascend C 程序出发，拆解编译产物，追踪 Kernel 的提交与执行过程，比较 CPU 调试、SIM 仿真和 NPU 真机三种运行路径实际内部到底发生了什么。

刚开始学习 Ascend C 时，和很多人一样，我运行了官方提供的 Hello World 示例，看到终端打印出预期的结果以后，很自然地就进入了下一个算子的学习。直到后来，我尝试在一台没有昇腾硬件的个人电脑上重新运行这个程序，才开始认真思考一个问题——**没有昇腾 NPU，能跑通一个 Kernel 程序吗**？

答案是可以的。在一台没有昇腾 NPU 硬件的本地电脑上，在 WSL 的 Linux 环境里分别用 CPU 调试和 SIM 仿真两种模式，跑通了 Ascend C 的最小 Kernel: Hello World。两份运行日志里都有这样一行输出。

```text
[Block (0/8)]: Hello World!!!
```

把相同的程序放到云端 NPU 服务器真机运行，检查日志，也能找到这句输出。去掉调试工具加上的前缀，按编号排好，三份日志里的 Hello World 从 0 到 7，完全相同。

这反倒引出了第二个问题。**本地和真机打印出同一句话，背后运行的是同一段机器代码吗？**

要弄清楚这件事，我们先从云端真机的构建产物看起。编译链接后，我们得到了一个名叫 `demo` 的可执行文件。可是在 Linux 终端里用 `file` 一查，却发现它是面向 ARM 处理器的。那么，NPU 执行的代码藏在哪里？程序又是怎样把打印任务交给 NPU 的？

# 一、一个最简单的程序，为什么需要两种处理器？

平常用 C 写 Hello World，在 `main()` 里调用一次 `printf` 就够了。Host CPU 执行到这里，按格式输出一行文字。如果只想看到这行字，当然用不着 NPU。

这次我们想让 **NPU 上的每个逻辑任务自己报出编号**。为此，[样例源码](../../lab/hello_world/src/hello_world.cpp)把打印放进了另一个函数，`main()` 负责启动它。把相隔几十行的两处代码放在一起看，差别就在函数名前面和后面的几个符号里。

```cpp
// 核函数定义
__global__ __vector__ void hello_world()
{
    printf("[Block (%ld/%ld)]: Hello World!!!\n",
           AscendC::GetBlockIdx(), AscendC::GetBlockNum());
}

// main() 中，创建 stream 之后
hello_world<<<8, 0, stream>>>();
```

在这次真机运行中，执行 `main()` 的主机 CPU 一侧称为 **Host**，接收任务的昇腾 NPU 一侧称为 **Device**。交给 Device 执行的函数叫作**核函数（Kernel）**。这里的 `__global__` 标出核函数入口，`__vector__` 指定由向量核执行这个 Kernel。

先看最后一行。如果 `hello_world` 是一个普通的 C++ 函数，CPU 可以直接转去执行函数体。但是，现在要把任务交给另一种处理器 NPU，Host 还得说明这次要启动多少份工作，把它们排到哪里。我们逐项看看 `<<< >>>` 里的三个启动参数。

- `8` 指定这次启动包含 8 个逻辑任务，称为 **Block**。每个 Block 都执行同一份核函数，`GetBlockIdx()` 给出自己的编号，`GetBlockNum()` 给出本次的总数。于是编号为 0 的 Block 打印出开头那行里的 `0/8`。
- `0` 对应保留参数 `l2ctrl`。本例用 `0` 表示空指针，官方示例中也常写作 `nullptr`。
- `stream` 指定这次任务所在的**流（Stream）**。Host 可以把任务按顺序提交到同一条流里，稍后再等这条流里的工作完成。这里只有一次 Kernel 启动。

![Host 提交 Kernel 与一般算子的内存传输路径](../assets/figures/gen/01-fig1-cpu-npu-dataflow.png)

*图 1　虚线表示 Host 提交任务，内存之间的实线表示一般算子的张量传输。本例没有输入输出张量。图中以耦合架构为例，N 是最后一个 AI Core 的编号。代码中的 8 个逻辑 Block 仅为方便理解。*

现在有了一个具体的矛盾。两段代码写在同一个 `.cpp` 文件里，一段要让 CPU 看得懂，一段要让 NPU 看得懂。两种处理器用的指令集不同，为什么构建之后只要启动一个 `demo`？

# 二、一份源码，最终生成了什么？

这一节不展开 ELF 格式百科，只顺着构建产物追清两件事：**Device 代码藏在哪里，以及 Host 进程启动后怎样找到它。**

## 先看 Linux 启动的那个文件

编译一个普通 C 程序时，可以先用 `gcc -c` 把源文件编译成可重定位目标文件（object file）`.o`，再把目标文件和所需的库链接成可执行程序。沿着这个过程找 Ascend C 的构建产物，也能找到熟悉的两步。

[云端 NPU 真机构建日志](../../lab/hello_world/report/npu-build-hello-world-analysis.md#12-编译与链接)里，毕昇编译器第一次把 `hello_world.cpp` 编译成 `hello_world.cpp.o`，第二次把这个目标文件链接成 `demo`。有个容易忽略的细节：[CMake 配置](../../lab/hello_world/src/CMakeLists.txt)把后缀为 `.cpp` 的源文件指定为 `LANGUAGE ASC`，实际编译命令里也有 `--asc-aicore-lang` 和 `--npu-arch=dav-2201`。工具链在处理这份源码时，已经知道 Device 侧要面向哪种架构。

可到了最后一步，检查 `demo` 的文件头，看到的仍然是 Host 的架构。下面摘出使用`readelf -h` 命令查看的 [ELF 头的两个字段](../../lab/hello_world/report/npu-build-hello-world-analysis.md#41-elf-文件类型)。

```text
Type:                              DYN (Position-Independent Executable file)
Machine:                           AArch64
```

ELF 是 Linux 中常用的目标文件和可执行文件格式。它的文件头说明这份文件的类型、面向的机器等信息。这里的 `AArch64` 对应云端 Host 的 64 位 ARM 指令集。再结合动态信息里的 `PIE` 标志，可以确认这是一个位置无关可执行文件（PIE），装入进程时可以有不同的起始地址。

文件头回答了 Linux 要启动什么程序。至于这个程序随身带了什么，还得往文件里面看。

## 在一个 ELF 里找到另一个 ELF

如果只检查最终的 `demo`，就算找到了 Device 代码，仍然不知道它是什么时候放进去的。于是我们往前退一步，先查**还没交给 Host 链接器的目标文件 `hello_world.cpp.o`**。

ELF 里不同用途的内容分放在不同的节（Section）中。`.text` 通常存放指令，`.data` 存放已初始化的可写数据。想知道还有哪些节，可以用 `readelf -W -S` 查看节表。展开节表，下面这条节记录值得注意：

```text
[Nr] Name              Type       Address          Off    Size
[ 3] .aicore_binary    PROGBITS   0000000000000000 000700 001bf0
```

节名里的 `aicore` 提供了线索，真正能帮我们取出这段内容的是后两列。`Off` 表示从文件开头数到哪里，`Size` 表示从这里开始取多少字节。这两个数以十六进制显示，所以从 `0x700` 开始，取出 `0x1bf0`，也就是 7152 字节。

取出来的头四个字节是 `7f 45 4c 46`，恰好是 ELF 文件开头的魔数（magic number）。把这段内容单独存成文件，再交给 `readelf`，它居然又能读出一套文件头、节表和符号表。里面有自己的 `.text`，还有一项与核函数对应的元数据 `.ascend.meta._Z11hello_worldv`。

这时再去查函数名，就会碰到两个看起来很像的结果。符号表把函数名和它所在的节、位置、大小联系起来。把[外层目标文件](../../lab/hello_world/report/npu-build-hello-world-analysis.md#52-目标文件中的符号位置)和[提取出的内层文件](../../lab/hello_world/report/npu-build-hello-world-analysis.md#72-内层-elf-与两侧的-hello_world-符号)并排看，区别就清楚了。

| 在哪份 ELF 里查 | 函数符号 | 所在位置 | 函数大小 |
| --- | --- | --- | ---: |
| 外层 AArch64 目标文件 | `hello_world` | 外层 `.text + 0x37c` | 64 字节 |
| 从 `.aicore_binary` 提取的 Device ELF | `hello_world()` | 内层 `.text + 0` | 2160 字节 |

如果查到第一个同名函数就停下，会把 Host 侧的 64 字节当作 NPU 要执行的代码。内层函数从它自己的代码节起点开始，恰好占满这段 2160 字节的 `.text`。余下的空间还装着文件头、只读数据、元数据和其他内容——这也解释了为什么提取出的 Device 程序比核函数本身大得多。

## 链接之后，哪一部分变了？

用同样的方法检查最终的 `demo`，也能找到 `.aicore_binary`。这一次，它在文件中的位置变了。

| 外层文件 | 节的文件偏移 | 提取长度 |
| --- | ---: | ---: |
| `hello_world.cpp.o` | `0x700` | 7152 字节 |
| `demo` | `0x32f00` | 7152 字节 |

长度相等还可能只是巧合。把两次提取的结果交给 `cmp` 命令 [逐字节比较](../../lab/hello_world/report/npu-build-hello-world-analysis.md#71-比较链接前后的字节)，返回值为 0。因此，**Device 程序在 Host 链接前就已经放进了目标文件；这次链接改变了它在外层文件中的位置，7152 字节的内容原样保留。**

这就是本例中 **Fatbin** 封装解决的问题：工具链把 Device 程序打包，让它随 Host 程序一起交付。Linux 可以按 AArch64 程序启动 `demo`，而 Device 程序作为一段数据，保留着自己完整的 ELF 结构。

> [!NOTE]  
> NVIDIA CUDA 也采用了类似的封装机制，称为 **Fatbinary（简称 Fatbin）**。NVCC 编译器将面向 GPU 的机器代码（Cubin）或中间表示（PTX）打包，嵌入 Host 目标文件中。一份 Fatbinary 还可以包含面向多种 GPU 架构的代码，由运行时选择适合当前 GPU 的版本。
> 
> 回看本次 Ascend C 实验，虽然具体的二进制组织方式有所不同，但两者解决了同一个问题——如何让面向不同指令集的程序，随同一个 Host 可执行文件一起交付。
> 
> 参考：[NVIDIA CUDA Compiler Driver — The CUDA Compilation Trajectory](https://docs.nvidia.com/cuda/cuda-compiler-driver-nvcc/index.html#the-cuda-compilation-trajectory)

## Device 程序换了位置，Host 怎样找到它？

假如现在要写一个函数，把内存中的这份 Device 程序交给运行时（runtime），最直接的写法是传入一个指针，再告诉它从这里读多少字节。

在外层目标文件的 `.data` 里，正好能找到这样的两个变量。`fatbinDataLength` 的值已经是 7152，`fatbinDataPtr` 对应的 8 个字节却全是零。难道 Host 拿到的是一个空指针？

答案在[重定位（relocation）记录](../../lab/hello_world/report/npu-build-hello-world-analysis.md#53-data-内容与重定位记录)里。编译目标文件时，最终地址还没确定，工具链可以先记下“这里应当填入 `.aicore_binary` 的起始地址”。等到 `demo` 装入进程，再根据这次的装载位置把地址补齐。

这也解释了为什么不能把文件偏移 `0x32f00` 直接填进指针。我们从磁盘文件里取数据，要从文件开头数；Host 程序运行时读内存，要用进程里的虚拟地址。在 `demo` 的节表中，同一个节的 `Off` 一栏是 `0x32f00`，`Address` 一栏则是 `0x62f00`。

```text
  [Nr] Name              Type            Address          Off    Size   ES Flg Lk Inf Al
  [26] .aicore_binary    PROGBITS        0000000000062f00 032f00 001bf0 00  WA  0   0 256
```

后者是链接时给这个节安排的虚拟地址。设本次装载偏移为 `B`，按 [`demo` 的动态重定位记录](../../lab/hello_world/report/npu-build-hello-world-analysis.md#62-demo-中的指针与长度)推算，指针的值应为 `B + 0x62f00`。这是 Host 进程中 Device ELF 的起点，不是 NPU 执行时的指令地址。

![Host ELF 中的 hello_world 占 64 字节，内嵌的 hello_world() 占 2160 字节。Host 的 .data 通过重定位和长度定位整份 Device ELF](../assets/figures/gen/01-fig2-elf-fatbin-reloc.png)

*图 2　Host 发射任务时取的是外层 `hello_world`（64 字节）的地址，Device 执行的是内层 `hello_world()`（2160 字节）。两份文件中的 `fatbinDataPtr` 都是零。红色虚线指向重定位目标，灰色双向箭头标出 `fatbinDataLength` 覆盖的整份 Device ELF（7152 字节）。图中仅选取部分内容，未按比例绘制。*

到这里，开头那个看起来矛盾的现象就解释通了：我们只启动了一个 Host 程序，它里面已经带着另一种处理器要用的代码。可文件放在那里，一行 Hello World 也不会自己打印出来。接下来回到 `main()`，看这份程序怎样被用起来。

# 三、得到可执行文件之后，Kernel 是怎样运行的？

## 先找到程序，再提交一次任务

Linux 启动 `demo`，把程序中需要装载的部分映射到 Host 进程。进入 `main()` 后，样例依次调用昇腾提供的 ACL 接口：用 `aclInit` 初始化运行环境，用 `aclrtSetDevice(0)` 选择 Device，再用 `aclrtCreateStream` 创建一条流。接下来就是我们一直在看的那一行：

```cpp
hello_world<<<8, 0, stream>>>();
```

上文中已经找到了 Device 程序的地址和长度，可这行代码只写了核函数名和启动配置。运行时（runtime）从哪里拿到那份 Device 程序？

还记得前面在 `.data` 节中找到的 `fatbinDataPtr` 和 `fatbinDataLength` 吗？毕昇编译器在编译过程中，还自动生成了一段运行在 Host 侧的[初始化代码](../../lab/hello_world/report/npu-build-hello-world-analysis.md#63-device-二进制的注册路径)。程序启动时，这段代码会读取上述两个变量，将 Device 程序的起始地址和长度交给运行时，完成二进制及核函数的注册。

注册 Device 程序时，运行时会返回一个标识整份程序的句柄（handle）。如果这份程序里有多个核函数，仅凭这个句柄，还不知道本次要执行哪一个。

当 `main()` 执行到 `hello_world<<<8, 0, stream>>>()` 时，Host 用这个句柄和核函数的符号名找到 `hello_world()`，再按指定的 8 个 Block 把任务提交到 `stream` 中。

**注册程序和发射任务是两件事。** 假设接下来把 `8` 改成 `4`，再发射一次同样的 Kernel，沿用的还是那份 Device 程序。这一次，`GetBlockNum()` 返回 4，参与打印的 Block 编号也就变成了 0 至 3。

## 启动调用返回，Host 就可以收尾了吗？

回到真机日志。有两行提示几乎挨在一起，第一行是样例自己打印的，第二行来自对同步接口返回值的检查。

```text
[HOST] Kernel launch call returned; waiting for Stream completion.
[HOST][OK] aclrtSynchronizeStream: ret=0
```

第一行只能说明 Host 已经执行到了启动语句的下一行。按通常的异步提交方式，Host 此时可以继续执行自己的代码，Device 上的任务可能还在运行。样例接下来就调用了 `aclrtSynchronizeStream(stream)`：如果任务还没完成，Host 会在这里等；如果任务已经完成，就不必再等这项工作。

对照[真机运行日志](../../lab/hello_world/report/npu-build-hello-world-analysis.md#21-手动执行)，第二行的 `ret=0` 是流同步成功的返回值。到这里，Host 才能据此确认此前提交到**这条流**的任务已经完成。若程序还有其他独立的流，这次同步并没有替它们作保证。样例随后销毁流、重置 Device 并结束 ACL 环境。

![Host 启动调用返回后等待流同步，Device 完成核函数执行，随后流同步成功返回](../assets/figures/gen/01-fig3-host-kernel.png)

*图 3　启动调用返回（①）时，Kernel 可能仍在执行。图中，Device 在 Host 等待期间完成了这次 Kernel（②）。流同步成功返回（③，`ret=0`）后，Host 才能据此确认这条流上此前提交的任务已完成。条长不代表实测耗时，8 个逻辑 Block 的排列不表示执行顺序或物理核映射。*

## 为什么流都销毁了，才看见 Hello World？

把刚才那两行日志再往下读几行，会看到一个有些反直觉的顺序。下面是[云端手动运行](../../lab/hello_world/report/npu-build-hello-world-analysis.md#21-手动执行)中连续的四行。

```text
[HOST][OK] aclrtSynchronizeStream: ret=0
[HOST][OK] aclrtDestroyStream: ret=0
[AIV Block 4/8] [Block (4/8)]: Hello World!!!
[AIV Block 5/8] [Block (5/8)]: Hello World!!!
```

如果把每行文字出现的时刻当成那条语句执行的时刻，似乎流销毁之后，Block 4 才开始打印。

这里需要区分两个时刻。一个是 Device 执行 `printf` 的时刻，另一个是 Host 终端显示打印内容的时刻。两者可能存在时间差。流同步成功返回，说明此前提交到这条流的任务已经完成，但并不保证打印内容已经全部显示在终端上。这份日志没有记录 Device 执行 `printf` 的时间戳，因此不能根据显示顺序推断 Block 4 在流销毁后才执行了 `printf`。

换一次运行，顺序还会变。手动运行先看到 4 至 7，再看到 0 至 3；脚本运行先看到 0，最后看到 7。两次都能数齐八个编号。要检查任务有没有完成，可以查同步结果；要检查每个 Block 有没有走到打印处，可以数编号。同样的道理，单凭终端上的显示顺序，无法判断各个 Block 在 Device 上执行 `printf` 的先后。况且，Block 编号是逻辑编号，这两份日志都没有记录各个 Block 被分配到了哪些物理核上。因此，我们也无法从中判断哪个物理核最先开始工作。

# 四、没有 NPU，为什么也能看到 Hello World？

## 先看一次没有打印的运行

既然 Device 程序已经装进了 `demo`，在没有 NPU 的电脑上也按真机模式构建，直接运行会怎样？

在[无卡对照测试](../../lab/hello_world/report/wsl-build-failed-analysis.md)中（同样使用 CANN 9.1.0），在 WSL2 里选择 `npu` 模式，构建成功，生成了适合本地 Host 的 `demo`。一运行，程序就停在了初始化这一步。

```text
[HOST][ERROR] aclInit: ret=500000
process_exit=1
```

`500000` 是这次 `aclInit` 的返回码，`1` 来自 `main()` 里初始化失败时执行的 `return 1`。程序连选择 Device 那一步都没走到，自然看不到 Kernel 打印。

开头本地能打印的两次运行，分别选了 `cpu` 和 `sim` 重新构建。它们和云端的程序都叫 `demo`。现在把[三次构建与运行记录](../../lab/hello_world/README.md)放在一起，顺着相同的启动语句各走一遍。

![同一份源码分别构建三个 demo。CPU 调用本机函数，SIM 由 Host 上的仿真模型执行 Device 指令，NPU 由物理芯片执行 Device 指令](../assets/figures/gen/01-fig4-run-paths.png)

*图 4　从三个 `demo` 中的蓝色区域沿箭头往下看，就能看出谁执行了打印逻辑。CPU 模式调用 Host 本机函数。SIM 和 NPU 模式带着相同的 Device ELF，分别由 Host 上的仿真模型和物理 NPU 执行其中的指令。图中的架构和字节数来自本次实验（CANN 9.1.0，`dav-2201`）。底部列出各模式的用途，本篇只检查了功能和执行路径。*

## CPU 调试也带着一份 Device 程序

读完第二节，很容易想到一个区分模式的办法：去找 `.aicore_binary`，有这个节的就是 Device 版本，没有的就是 CPU 版本。

实际一查，[三份程序都有这个节](../../lab/hello_world/README.md#内嵌的-device-elf)。从 CPU 版里还能提取出一份完整的 Device ELF，足有 128376 字节，比真机版里的 7152 字节大得多。

文件大小相差近 18 倍，核函数的代码也相差这么多吗？展开[这份内嵌 ELF 的节表](../../lab/hello_world/report/cpu-build-hello-world-analysis.md#41-提取内嵌二进制)，会发现其中还有大量调试信息、重定位记录和符号表。存放指令的 `.text` 节占 2180 字节，只比真机版的 2160 字节多了 20 字节。

那么，怎么判断这次打印究竟用到了哪份代码？

答案在[CPU 调试库的执行过程](../../lab/hello_world/report/cpu-build-hello-world-analysis.md#31-父进程和子进程的分工)里。用 `--run-mode=cpu` 构建后，程序执行到启动语句时，调试库会为每个 Block 创建一个子进程。子进程在本机 CPU 上调用编译成 x86-64 代码的 `hello_world()`，读取自己的 Block 编号并打印。

父进程要等这些子进程退出，启动调用才返回。这也解释了为什么在[本次 CPU 运行日志](../../lab/hello_world/report/cpu-build-hello-world-analysis.md#12-运行日志)里，八行 Hello World 全都出现在 Host 提示启动调用返回之前。这个顺序不能用来推断真机上的异步执行过程。

![父进程通过 fork() 创建 8 个子进程，图中展开 Block 0、3、7，并用红色标出父进程等待子进程退出的 waitpid()](../assets/figures/gen/01-fig5-cpu-block-processes.png)

*图 5　CPU 调试时，8 个子进程各负责一个 Block，调用同一个 x86-64 本机函数 `hello_world()`。父进程逐个回收子进程后，启动调用才返回。*

那 `main()` 里的 Device 选择、流同步为什么也能成功？这份 CPU 程序还链接了 `libcpudebug_acl_stub.so`。调试环境用桩函数（stub）替代部分 ACL 操作，让 Host 代码在没有物理 NPU 时也能往下走。因此，即便日志里出现了 `aclrtSetDevice: ret=0`，也不能据此认定程序访问了真机。

现在可以确认，打印用到了 Host 上的函数。而且[八份调试检查日志](../../lab/hello_world/report/cpu-build-hello-world-analysis.md#32-调试日志)都报告 `set_ffts_base_addr` 不受支持。可见，即使打印完全符合预期，也要留意调试环境覆盖了哪些操作。

## SIM 和 CPU 调试有什么区别？

换成 SIM 模式，源码里的 `hello_world<<<8, 0, stream>>>()` 一行没变。电脑上没有物理 NPU，Host 提交的任务怎么交给仿真模型？

先看[链接命令](../../lab/hello_world/report/sim-build-hello-world-analysis.md#11-配置-sim-模式)。构建脚本指定 `CMAKE_ASC_RUN_MODE=sim` 后，毕昇在链接 `demo` 时用 `-lruntime_camodel` 和 `-lnpu_drv_camodel` 引入两份仿真库。用 `readelf -W -d` 查看这份 `demo` 的[动态段](../../lab/hello_world/report/sim-build-hello-world-analysis.md#21-仿真库与动态依赖)，摘出相关的几行（用 `$HOME` 代替用户主目录）。

```text
(RPATH)   Library rpath: [$HOME/Ascend/cann-9.1.0/tools/simulator/dav_2201/lib]
(NEEDED)  Shared library: [libruntime_camodel.so]
(NEEDED)  Shared library: [libnpu_drv_camodel.so]
(NEEDED)  Shared library: [libascendcl.so]
(NEEDED)  Shared library: [libruntime.so]
```

链接命令里，仿真库目录出现了两次。`-L` 告诉链接器构建时去哪里找库，`-rpath` 则把这个目录写进了 `demo` 的 `RPATH`。启动 `demo` 时，Linux 动态链接器按 `NEEDED` 列出的库名，在 `RPATH` 等搜索路径中查找并加载对应的 `.so` 文件。

注意，`demo` 仍然依赖 `libruntime.so`。两份仿真库排在它前面，这样动态链接器解析同名接口时，会优先查找仿真库提供的实现。

`libruntime_camodel.so` 为仿真环境提供运行时支持，`libnpu_drv_camodel.so` 则在软件中模拟 NPU 驱动的行为。这样，Host 仍然通过原来的接口提交 Kernel，由运行在 Host 上的仿真模型执行 Device 指令。

这次运行中，[启动日志](../../lab/hello_world/report/sim-build-hello-world-analysis.md#12-模型启动与-kernel-输出)里出现了 `Model Init Success!`。[模型的任务记录](../../lab/hello_world/report/sim-build-hello-world-analysis.md#41-从任务记录找到指令日志)里还有一项向量任务，`block_dim = 8`，正好对应启动语句里的 `8`。

模型执行的是哪份代码？[仿真日志中记录的指令](../../lab/hello_world/report/sim-build-hello-world-analysis.md#43-逐条比对机器码)与 SIM 版 `demo` 内嵌的 Device ELF 中对应位置的机器码逐条吻合。再从本地 SIM 和云端 NPU 的构建产物中分别取出 Device ELF，[逐字节比较](../../lab/hello_world/README.md#内嵌的-device-elf)后发现，尽管两台机器的 Host 架构不同，**这两份 7152 字节的 Device 程序完全相同**。

![SIM 版 demo 加载两份仿真库，初始化时注册 Device ELF，随后由 main() 发射 Kernel。仿真模型在一项 AIV 任务中执行 8 个逻辑 Block](../assets/figures/gen/01-fig6-sim-runtime.png)

*图 6　SIM 模式下，Host 上的仿真模型执行一项包含 8 个逻辑 Block 的向量任务。图中的等号只表示两份内嵌的 Device ELF 逐字节相同。*

这就回答了开头的问题。CPU 调试直接执行本机函数。SIM 和 NPU 在本例中使用同一份 Device 程序，前者由软件模型模拟执行，后者由物理 NPU 执行。

两份 Device ELF 逐字节相同，说明它们携带的机器代码相同。这次实验只采集了仿真模型的指令日志。仅凭文件内容，还无法判断真机运行时实际执行了哪些指令、各个 Block 如何调度，以及每条指令耗费多少周期。

# 五、打印出 Hello World，究竟证明了什么？

如果只看到一张八行 Hello World 的截图，还不足以判断一次真机验证是否通过——我们还需要对照构建记录（确认模式与运行机器）、Kernel 启动调用的返回提示、流同步的返回值，以及每个编号的出现次数。把这套检查用到[三份脚本日志](../../lab/hello_world/README.md#脚本运行结果)上，情况是这样的：

| 模式 | 谁执行了打印逻辑 | 日志中 Block 正文出现的顺序 | Stream 同步返回值 |
| --- | --- | --- | --- |
| CPU | Host 上的调试子进程 | 1、6、3、2、0、4、5、7 | 0 |
| SIM | Host 上的目标仿真模型 | 0、1、2、3、4、5、6、7 | 0 |
| NPU | 云端物理 NPU | 0、1、2、3、4、5、6、7 | 0 |

构建成功，说明相应的程序已经生成；八个编号各出现一次，说明这八个逻辑任务都走到了打印位置；七项 ACL 检查均返回 0，结合各自的环境，可以判断本例在三条路径上都完成了预期的功能检查。

实际开发时，可以根据要验证的问题选择运行模式。

| 开发目的 | 优先选择 | 主要关注内容 |
| --- | --- | --- |
| 调试核函数逻辑 | CPU | 设置断点、查看变量、检查分支和基本功能 |
| 分析目标指令的执行过程 | SIM | 查看指令执行记录、流水线和仿真资源使用情况 |
| 验证实际部署效果 | NPU | 核对计算结果，测量执行耗时和吞吐量，定位性能瓶颈 |

但下面三个问题，仅靠 Hello World 实验依然答不上来：

- **八个物理核同时工作了吗？** 八个编号来自启动配置。哪怕八行文字紧挨在一起，也没有给出各个物理核执行任务的起止时间。
- **算对了吗？** 我们事先知道应该出现哪些编号，所以能检查打印结果。这里没有输入张量，也没有可与参考值比较的输出张量，还谈不上验证数值计算。
- **跑得快吗？** 这次没有在目标 Device 上为 Kernel 单独计时。仿真模型走过的周期、Host 跑完仿真花的时间，都不能直接当作真机耗时。

# 六、当 Hello World 变成一次向量加法

沿用刚才的 8 个 Block，把打印换成一个再简单不过的计算：

$$
z_i = x_i + y_i, \qquad 0 \le i < 1000
$$

刚才第 7 号 Block 只要知道自己输出 `[Block (7/8)]`，就能完成全部工作。现在只知道自己排在最后，够不够？

假设每个 Block 最多处理连续的 128 个元素。前七个处理完 $7 \times 128 = 896$ 个，第 7 号就要从下标 896 开始，到 999 结束，只剩 104 个元素。如果仍然照搬前面的长度，就会多处理 24 个。发射语句里的 `8` 没有替我们解决这个问题。

![1000 个元素分给 8 个逻辑 Block。Block 7 将下标 896 到 999 的 104 对输入逐项相加并写回结果，红线右侧的 24 个位置越界](../assets/figures/gen/01-fig7-vector-add-tail.png)

*图 7　上方标出 8 个逻辑 Block 各自负责的下标范围。下方沿同一列往下看，Block 7 搬入 `x` 和 `y` 中下标相同的两个元素，相加后把结果写回 `z` 的同一位置。红线左侧有 104 对有效输入，右侧的 24 个位置已越界，不能读写。图中只示意数据切分与搬运，未执行向量加实验。*

即使分好了工，这 104 对输入又在哪里？假设数据最初在 Host 内存里，结果最后也要交给 Host 检查。Host 需要准备 Device 缓冲区，安排输入传输；轮到第 7 号 Block 时，它要怎样把自己负责的那段数据送到计算单元，又怎样写回结果？等到 Host 要逐项核对答案时，还得确认结果已经拷回。

前面找到的 7152 字节装着 Hello World 的 Device 程序。换成向量加，除了要装载新的核函数，每次启动还得准备这次要算的两组输入。**把程序交给 Device 之后，怎样把数据送到计算单元？**

向量加里，算完一个位置就可以接着算下一个位置；换成矩阵乘法，同一行输入会参与多个输出的计算。要是每算一个结果就把这行数据重新搬一遍，代价有多大？硬件又能怎样帮我们把已经搬进来的数据多用几次？

第 02 篇先打开 NPU 内部，看看 Vector、Cube、存储和搬运资源各自做什么。第 03 篇再回到向量加，沿着输入搬入、局部计算、结果写回和参考值校验，走完一次真正的计算。

---

# 实验环境与边界说明

## 环境与样本范围
- 本文构建与运行记录均使用 CANN 9.1.0，编译目标为 `dav-2201`。
- 本地 CPU 和 SIM 模式运行在 x86-64 的 WSL2 环境下，云端 NPU 运行在 AArch64 Host 上，实际 NPU 型号未记录。
- 文中的节名、编译器生成符号和字节布局仅代表本次样例，不同 CANN 版本或构建配置可能采用不同的 Fatbin 组织方式。

## 静态分析与未验证范围

- 文中装载后的 Host 指针值（`B + 0x62f00`）由重定位记录推导得出，未读取运行中进程的内存；
- 注册分支的实际触发时刻、Device 最终装载地址以及 CPU 桩库对内嵌 Device ELF 的具体处理过程均未动态跟踪；
- 云端未采集真机指令轨迹，也未进行 Kernel 单独计时。
- 无卡 `npu` 模式失败测试中，单凭返回码 `500000` 也不能把原因唯一归结为缺少物理硬件。

# 参考资料与延伸阅读

## 样例源码与实验记录

- **样例来源**　[CANN Samples 的 Hello World 示例](https://gitcode.com/cann/cann-samples/blob/3a85e824537feaef646bd89eb4d0e799cc2886b5/Samples/0_Introduction/01_simd_cpp_api/00_quickstart/hello_world/hello_world.asc)演示了核函数启动与打印。本文使用的 [`hello_world.cpp`](../../lab/hello_world/src/hello_world.cpp) 还检查了 ACL 接口的返回值，并在启动调用返回后打印提示。
- **复现实验**　[三种运行模式对照](../../lab/hello_world/README.md)汇总了构建环境和运行结果。三种模式共用一份 [CMake 配置](../../lab/hello_world/src/CMakeLists.txt)，分别用 [CPU](../../lab/hello_world/cpu-build.sh)、[SIM](../../lab/hello_world/sim-build.sh) 和 [NPU](../../lab/hello_world/npu-build.sh) 脚本构建运行。
- **真机与无卡对照**　[NPU 构建与产物分析](../../lab/hello_world/report/npu-build-hello-world-analysis.md)记录了 Device ELF 的提取、重定位、注册和真机输出。[WSL2 无卡运行记录](../../lab/hello_world/report/wsl-build-failed-analysis.md)展示了同样选择 `npu` 模式时，程序在 `aclInit` 处退出的过程。
- **CPU 调试**　[CPU 调试与 Block 执行过程](../../lab/hello_world/report/cpu-build-hello-world-analysis.md)从函数指针追到本机函数，再对照调试库源码解释父子进程的分工。
- **SIM 仿真**　[SIM 构建与指令比对](../../lab/hello_world/report/sim-build-hello-world-analysis.md)将仿真日志中的指令与 Device ELF 中的机器码逐条比对。[Host 反汇编附录](../../lab/hello_world/report/appendix-sim-host-disasm.md)保留了从启动语句追到任务提交接口的过程。

## 昇腾官方文档与技术文章

- **Host 与 Device**　[异构系统](https://asc.gitcode.com/guide/programming_guide/programming_model/heterogeneous_system.html)介绍两侧的内存空间和任务下发。图 1 的耦合架构和 PCIe 连接分别参考 [CANN 8.0.RC3《基本架构》](https://www.hiascend.com/doc_center/source/zh/canncommercial/80RC3/developmentguide/opdevg/Ascendcopdevg/atlas_ascendc_10_0008.html)和[《昇腾产品形态说明》](https://www.hiascend.com/doc_center/source/zh/mindcluster/60rc1/description/productform/昇腾产品形态说明.pdf)。
- **核函数与启动参数**　[Ascend C SIMD 内置关键字](https://asc.gitcode.com/guide/programming_guide/language_extension/simd_builtin_keywords.html)解释了 `__global__`、`__vector__` 和 `<<< >>>` 中的启动配置。
- **编译与链接**　[CANN 9.1.0 毕昇编译器概述](https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910/compiler/BishengCompiler/atlas_bisheng_10_0001.html)和 [AI Core 编译基本用法](https://asc.gitcode.com/guide/programming_guide/compilation_and_execution/operator_compilation/ai_core_operator_compilation.html)介绍了 Host 与 Device 混合源码的编译流程。
- **流同步**　[CANN 9.0.0《Stream 概念》](https://www.hiascend.com/doc_center/source/zh/canncommercial/900/programug/acldevg/runtime_doc_dev_0011.html)介绍同一条流中任务的执行顺序。[CANN 9.1.0《显式同步》](https://www.hiascend.com/document/detail/zh/CANNCommunityEdition/910/others/acldevg/runtime_doc_dev_0014.html)说明了 Host 调用 `aclrtSynchronizeStream` 时等待哪些任务。
- **调试与仿真**　[《一文掌握 Ascend C 孪生调试》](https://www.hiascend.com/zh/developer/techArticles/20231215-2)介绍 CPU 调试、仿真调试和上板调试的分工。[CPU 域孪生调试](https://asc.gitcode.com/guide/programming_guide/debug_and_tuning/functional_debug/cpu_twin_debug.html)进一步说明了本机编译和部分 ACL 接口的桩实现。

Ascend C 在线开发文档会随版本更新。本文的编译参数、二进制布局和运行结果以本次 CANN 9.1.0 实验记录为准。

## ELF、动态链接与 CUDA 对照

- **从源码到进程**　本系列的[《编译、链接与装载》](../../lab/compile_link_load/README.md)用小型 C 程序演示如何查找符号、追踪重定位和核对共享库的装载过程。
- **ELF 字段**　对照 [GNU `readelf` 手册](https://sourceware.org/binutils/docs/binutils/readelf.html)和 ELF gABI 中的[文件头](https://gabi.xinuos.com/elf/02-eheader.html)、[节表](https://gabi.xinuos.com/elf/03-sheader.html)、[符号表](https://gabi.xinuos.com/elf/05-symtab.html)、[重定位](https://gabi.xinuos.com/elf/06-reloc.html)与[程序装载](https://gabi.xinuos.com/elf/08-pheader.html)，可以复核第二节中的文件偏移、符号大小和虚拟地址。`DF_1_PIE` 的定义见 [glibc 的 `elf.h`](https://github.com/bminor/glibc/blob/master/elf/elf.h)。
- **共享库查找**　[Linux 动态链接器手册 `ld.so(8)`](https://man7.org/linux/man-pages/man8/ld.so.8.html)介绍了共享库的搜索顺序，可对照第四节中仿真库的 `NEEDED` 和 `RPATH` 条目。
- **CUDA Fatbinary**　NVIDIA 的 [The CUDA Compilation Trajectory](https://docs.nvidia.com/cuda/cuda-compiler-driver-nvcc/index.html#the-cuda-compilation-trajectory)介绍了 NVCC 如何把 Device 代码嵌入 Host 目标文件，供第二节对照阅读。
