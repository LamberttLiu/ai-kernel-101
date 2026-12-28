---
experiment_time: 2026-12-21
last_edit_time: 2026-12-28
description: Ascend C Hello World（SIM 模式）第 3 章对应的 Host 符号表、反汇编、重定位与字节核对记录。
---
# 附录：SIM 构建 Host 反汇编与符号取证

本附录对应[Ascend C Hello World 的 SIM 构建与指令比对](sim-build-hello-world-analysis.md)第 3 章，保留 Host 侧的符号表、反汇编、重定位记录与字节核对。x86-64 寄存器、AT&T 语法与寻址方式可对照[x86-64 汇编与执行模型速查](../../compile_link_load/report/appendix_x86_64_asm.md)。

下文复核命令统一以 `lab/hello_world/results/` 为工作目录。原始 `object-disasm.log` 和 `host-disasm.log` 保留了相对于 `lab/hello_world/` 的输入路径。例如，`host-disasm.log` 中的 `results/sim-build/build/demo` 对应下文的 `sim-build/build/demo`。

## 发射语句的符号表与反汇编

**区分两个同名函数。** 用 `readelf` 读取 Host 目标文件的符号表。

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

## 链接后调用地址与重定位核对

用 `llvm-objdump` 反汇编链接后的 `demo`，将结果保存到 `sim-build-extra/host-disasm.log`。

```bash
"$HOME/Ascend/cann-9.1.0/bin/llvm-objdump" -d -C --no-show-raw-insn \
  sim-build/build/demo > sim-build-extra/host-disasm.log
```

以下摘自 `host-disasm.log` 第 270、288、324、326、329 行。左列为 `demo` 中的链接地址。

```text
000000000001faf0 <hello_world>:
000000000001fb30 <main>:
           1fbc5:   leaq   -220(%rip), %rdi  # 0x1faf0
           1fbd0:   movl   $8, %esi
           1fbdd:   callq  0x1f9a0
```

`leaq` 算出的 `0x1faf0` 正好是 Host 函数 `hello_world` 的入口。`callq` 的目标则是 `0x1f9a0`。用[发射语句的符号表与反汇编](#发射语句的符号表与反汇编)中符号表的位置核对，封装函数在 `main` 前面 `0x190` 字节，链接后这段距离保持不变。

```text
目标文件中    main - __cce_rtKernelEagerLaunch = 0x360 - 0x1d0 = 0x190
可执行文件中  main - callq 的目标              = 0x1fb30 - 0x1f9a0 = 0x190
```

**调用目标与重定位位置。** 目标文件中，`callq` 从 `0x40d` 开始，占 5 字节。首字节是操作码，后 4 字节是相对位移，链接器从 `0x40e` 开始填写。CPU 将位移加到下一条指令的地址上，得到调用目标。

- 链接前，位移暂为 0，反汇编器显示 `0x40d + 5 + 0 = 0x412`。
- 链接后，位移为 `-0x242`，目标是 `0x1fbdd + 5 - 0x242 = 0x1f9a0`。

重定位记录中的 `-0x4` 用来补偿位移字段起点到下一条指令之间的 4 字节。[链接与重定位实验](../../compile_link_load/report/03_link_and_relocation.md)中的 `call add_bias` 使用相同的寻址方式。

## 封装函数反汇编与栈槽核对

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

## 符号名栈传递与字节核对

**Kernel 名称的传递。** `main` 除了传入 Host 函数地址，还通过栈传入 Kernel 名称的地址。以下摘自 `object-disasm.log` 第 301–303、147 行，前一组指令位于 `main`，最后一条位于 `__cce_rtKernelEagerLaunch`。

```text
             3ea:   leaq   (%rip), %rax  # 0x3f1
00000000000003ed:   R_X86_64_PC32    .L__unnamed_1-0x4
             3f1:   movq   %rax, (%rsp)

             20e:   movq   16(%rbp), %rsi
```

`symbols.log` 第 23 行显示，`.L__unnamed_1` 位于第 8 号节，节内偏移为 `0x10a`，长度为 17 字节。`sections.log` 第 15 行显示，第 8 号节 `.rodata.str1.1` 的文件偏移为 `0x2278`。两者相加得到该符号在目标文件中的偏移 `0x2382`。用 `hexdump -C` 从这里读取 17 字节。

```bash
hexdump -C -s $((0x2278 + 0x10a)) -n 17 sim-build/build/CMakeFiles/demo.dir/hello_world.cpp.o
```

```text
00002382  5f 5a 31 31 68 65 6c 6c  6f 5f 77 6f 72 6c 64 76  |_Z11hello_worldv|
00002392  00                                                |.|
00002393
```

前 16 字节组成字符串 `_Z11hello_worldv`，与[主报告](sim-build-hello-world-analysis.md)第 2.3 节元数据节名 `.ascend.meta._Z11hello_worldv` 的后缀一致。最后一个字节为 `00`，即字符串终止符 `\0`。

`main` 将字符串地址写入 `(%rsp)`。`callq` 压入返回地址，封装函数在入口处保存旧的 `%rbp`，两者各占 8 字节。建立栈帧后，`0x20e` 处的指令从 `16(%rbp)` 取出字符串地址，放入 `%rsi`，作为 `AscendGetFuncFromBinary` 的第二个参数。

```text
高地址  16(%rbp)  字符串地址（main 写入 (%rsp) 的参数）
         8(%rbp)  返回地址（callq 压入，8 字节）
低地址   0(%rbp)  旧 %rbp（函数入口保存，8 字节）
```

## 二进制注册链与初始化入口核对

在 [Host 目标文件的反汇编](#封装函数反汇编与栈槽核对)中，`0x207` 处的指令从该目标文件的 `.bss` 起点读取 `AscendGetFuncFromBinary` 的第一个参数。`symbols.log` 第 3、11、19 行显示，这里存放的是 `binHandle`。它标识整份 Device 二进制，查找得到的函数句柄则标识其中一个 Kernel。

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

**初始化入口。** 用 `readelf` 检查 `demo` 中的 `.init_array` 节和第二个表项的动态重定位记录。

```bash
readelf -W -S sim-build/build/demo | grep '\.init_array'
readelf -W -r sim-build/build/demo | grep '000000000003bd80'
```

```text
  [21] .init_array       INIT_ARRAY      000000000003bd78 039d78 000018 00  WA  0   0  8
000000000003bd80  0000000000000008 R_X86_64_RELATIVE                         1fde0
```

`.init_array` 的起始地址为 `0x3bd78`，长度为 `0x18` 字节。每个表项占 8 字节，第二项位于 `0x3bd80`。该项的重定位类型为 `R_X86_64_RELATIVE`，加数为 `0x1fde0`，装载后的初始化函数地址为程序装载基址加 `0x1fde0`。

`host-disasm.log` 第 440–441 行显示，`0x1fde0` 处的指令与目标文件中的 `cceModuleCtor` 对应。

**链接后核对 `binHandle` 的位置。** 从 `sections.log` 第 70 行读取 `demo` 中 `.bss` 的起始地址，再对照 `host-disasm.log` 第 162、197 行的注册与查找指令。

```bash
sed -n '70p' sim-build-extra/sections.log
sed -n '162p;197p' sim-build-extra/host-disasm.log
```

```text
  [30] .bss              NOBITS          000000000003f760 03c758 0007b8 00  WA  0   0 32
   1f945:  leaq  130588(%rip), %rdx  # 0x3f768
   1f9d7:  movq  130442(%rip), %rdi  # 0x3f768
```

注册时的 `leaq` 取得 `binHandle` 的地址，查找时的 `movq` 从同一地址读出句柄。两条指令指向的链接地址均为 `0x3f768`。减去 `demo` 中 `.bss` 的起始地址，得到节内偏移 `0x3f768 - 0x3f760 = 0x8`。
