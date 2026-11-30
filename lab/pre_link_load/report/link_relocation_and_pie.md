---
creat_time: 2026-11-29
last_edit_time: 2026-11-29
description: 在目标文件的基础上，加上链接成可运行二进制，继续进一步分析。
---
# 第 2 部分：链接、重定位与位置无关代码

接着[第 1 部分](obj_from_src_to_elf.md)的方法，先用 `Ndx` 和 `Value` 找到符号所在的节及其节内位置，再追踪另一个目标文件怎样引用它。用同一组源码继续构建普通可执行文件、PIE 和共享库，比较它们的 ELF 头、程序头和动态表。

以下是待执行的实验步骤。预期现象用来指导检查，以实际命令回显为准。建议在 Linux 上使用 GCC 和 GNU Binutils。

## 第 1 阶段：链接器怎样处理跨文件引用？

### 准备两个源文件

沿用 `bias` 和 `scratch`。`provider.c` 定义这两个变量与 `add_bias` 函数，`link_main.c` 调用 `add_bias` 并定义初值为 `&bias` 的全局指针。这样可以分别检查一条代码引用和一条数据引用。

`provider.c` 代码如下：

```c
int bias = 7;
int scratch;

static void update_scratch(void)
{
    scratch += bias;
}

int add_bias(void)
{
    update_scratch();
    return scratch;
}
```

`link_main.c` 代码如下：

```c
extern int bias;
extern int add_bias(void);

int *bias_ptr = &bias;

int main(void)
{
    return add_bias() == *bias_ptr ? 0 : 1;
}
```

从仓库根目录按顺序执行本节命令。先把源码复制到构建目录，再在该目录中编译和分析产物。

```bash
workdir="lab/pre_link_load/results/link_test"
mkdir -p "$workdir"
cp lab/pre_link_load/src/link_main.c lab/pre_link_load/src/provider.c "$workdir/"
cd "$workdir"
```

### 先看定义和引用

```bash
gcc -O0 -fno-pie -fno-common -c link_main.c -o main.o
gcc -O0 -fno-pie -fno-common -c provider.c -o provider.o
```

使用 `readelf` 观察目标文件回显：

```bash
$ readelf -W -s main.o provider.o

File: main.o

Symbol table '.symtab' contains 7 entries:
   Num:    Value          Size Type    Bind   Vis      Ndx Name
     0: 0000000000000000     0 NOTYPE  LOCAL  DEFAULT  UND 
     1: 0000000000000000     0 FILE    LOCAL  DEFAULT  ABS link_main.c
     2: 0000000000000000     0 SECTION LOCAL  DEFAULT    1 .text
     3: 0000000000000000     8 OBJECT  GLOBAL DEFAULT    3 bias_ptr
     4: 0000000000000000     0 NOTYPE  GLOBAL DEFAULT  UND bias
     5: 0000000000000000    34 FUNC    GLOBAL DEFAULT    1 main
     6: 0000000000000000     0 NOTYPE  GLOBAL DEFAULT  UND add_bias

File: provider.o

Symbol table '.symtab' contains 7 entries:
   Num:    Value          Size Type    Bind   Vis      Ndx Name
     0: 0000000000000000     0 NOTYPE  LOCAL  DEFAULT  UND 
     1: 0000000000000000     0 FILE    LOCAL  DEFAULT  ABS provider.c
     2: 0000000000000000     0 SECTION LOCAL  DEFAULT    1 .text
     3: 0000000000000000    31 FUNC    LOCAL  DEFAULT    1 update_scratch
     4: 0000000000000000     4 OBJECT  GLOBAL DEFAULT    3 bias
     5: 0000000000000000     4 OBJECT  GLOBAL DEFAULT    4 scratch
     6: 000000000000001f    21 FUNC    GLOBAL DEFAULT    1 add_bias
```

```bash
$ readelf -W -S main.o
There are 14 section headers, starting at offset 0x2a0:

Section Headers:
  [Nr] Name              Type            Address          Off    Size   ES Flg Lk Inf Al
  [ 0]                   NULL            0000000000000000 000000 000000 00      0   0  0
  [ 1] .text             PROGBITS        0000000000000000 000040 000022 00  AX  0   0  1
  [ 2] .rela.text        RELA            0000000000000000 0001c8 000030 18   I 11   1  8
  [ 3] .data             PROGBITS        0000000000000000 000068 000008 00  WA  0   0  8
  [ 4] .rela.data        RELA            0000000000000000 0001f8 000018 18   I 11   3  8
  [ 5] .bss              NOBITS          0000000000000000 000070 000000 00  WA  0   0  1
  [ 6] .comment          PROGBITS        0000000000000000 000070 00002e 01  MS  0   0  1
  [ 7] .note.GNU-stack   PROGBITS        0000000000000000 00009e 000000 00      0   0  1
  [ 8] .note.gnu.property NOTE            0000000000000000 0000a0 000020 00   A  0   0  8
  [ 9] .eh_frame         PROGBITS        0000000000000000 0000c0 000038 00   A  0   0  8
  [10] .rela.eh_frame    RELA            0000000000000000 000210 000018 18   I 11   9  8
  [11] .symtab           SYMTAB          0000000000000000 0000f8 0000a8 18     12   3  8
  [12] .strtab           STRTAB          0000000000000000 0001a0 000024 00      0   0  1
  [13] .shstrtab         STRTAB          0000000000000000 000228 000071 00      0   0  1
Key to Flags:
  W (write), A (alloc), X (execute), M (merge), S (strings), I (info),
  L (link order), O (extra OS processing required), G (group), T (TLS),
  C (compressed), x (unknown), o (OS specific), E (exclude),
  D (mbind), l (large), p (processor specific)
```

先在两个符号表里找 `bias`、`add_bias`。预期它们在 `main.o` 中是 `UND`，在 `provider.o` 中有定义。再找 `main.o` 的 `bias_ptr`。它有自己的节编号和节内偏移，说明指针对象已经有存储位置。它的初值需要引用另一个目标文件定义的 `bias`，下一步从重定位表追踪这层关系。

### 再看重定位要求链接器修补哪里

```bash
readelf -W -r main.o
objdump -d -r main.o
```

> [!TIP]
> **怎么连读节表、符号表和重定位表**
>
> - 先找指向 `add_bias` 的记录。用重定位节在节表里的 `Inf` 确认它作用于哪个节，再去反汇编里找这条记录。对于 `ET_REL`，重定位的 `Offset` 是待修改位置在目标节内的偏移。它可能指向指令内部的操作数字段。
> - 再找指向 `bias` 的记录。用 `bias_ptr` 的 `Ndx` 确认指针对象所属的节，再核对该重定位作用的节以及 `Offset` 是否与 `bias_ptr` 的 `Value` 对应。有些工具链会使用 `.data.rel` 等节名，按本机的节表识别即可。
> - 每条记录挑出三项：**修补位置、被引用的符号、重定位类型**。如果回显来自 `RELA` 重定位节，再连同类型记录它的显式加数。具体类型由目标架构决定。

### 对照链接失败与成功

先故意省略 `provider.o`。预期链接器会报告由 `main.o` 引用的 `add_bias` 或 `bias` 未定义。保存实际诊断和退出状态，再执行成功的命令。

```bash
gcc -no-pie main.o -o app-missing
printf 'incomplete link exit status: %s\n' "$?"

gcc -no-pie main.o provider.o -o app-exec
./app-exec
printf 'program exit status: %s\n' "$?"
```

链接成功后，对照同一个调用点在链接前后的表现，并检查最终文件还保留哪些重定位。

```bash
objdump -d --disassemble=main app-exec
readelf -W -s app-exec
readelf -W -r app-exec
```

记录一处能够定位目标的调用指令，再去符号表核对 `add_bias`。构建时链接器先找到符号定义，再按对应的重定位类型修补引用。最终可执行文件仍可能包含供动态链接器处理的其他重定位。检查前后两份回显时，以具体引用为单位判断由哪个阶段处理。

这一阶段留下两条证据链。第一条从 `main.o` 的调用指令追到 `provider.o` 的 `add_bias` 定义，再追到 `app-exec` 的调用目标。第二条以 `bias_ptr` 为起点，用节编号与节内偏移定位指针槽，再找到引用 `bias` 的重定位记录。两条都按「命令 → 关键回显 → 判断」记录。

## 第 2 阶段：怎样区分普通可执行文件、PIE 和共享库？

### 显式控制代码生成和链接

保留上一阶段的 `app-exec`。在同一个目录用相同源码构建 PIE，并用 `provider.c` 构建共享库。

```bash
gcc -O0 -fPIE -fno-common -c link_main.c -o main.pie.o
gcc -O0 -fPIE -fno-common -c provider.c -o provider.pie.o
gcc -pie main.pie.o provider.pie.o -o app-pie

gcc -O0 -fPIC -fno-common -c provider.c -o provider.pic.o
gcc -shared provider.pic.o -o libprovider.so

./app-pie
printf 'PIE exit status: %s\n' "$?"
```

> [!TIP]
> **这些选项分别在哪一步生效**
>
> | 阶段     | 选项                               | 本实验的用途                                                                        |
> | -------- | ---------------------------------- | ----------------------------------------------------------------------------------- |
> | 代码生成 | `-fno-pie`、`-fPIE`、`-fPIC` | 分别用于普通可执行文件的输入、PIE 的输入、共享库的输入。这里的 PIC 指位置无关代码。 |
> | 链接     | `-no-pie`、`-pie`、`-shared` | 分别生成普通可执行文件、位置无关可执行文件、共享库。                                |

### 用 ELF 证据判断文件类型

```bash
file main.o main.pie.o provider.pic.o app-exec app-pie libprovider.so
readelf -h main.o main.pie.o provider.pic.o app-exec app-pie libprovider.so
readelf -W -l app-exec app-pie libprovider.so
readelf -W -d app-exec app-pie libprovider.so
```

先预测每个文件的 `Type`。在本实验的常见 Linux GCC 环境里，三个 `.o` 预期是 `ET_REL`，`app-exec` 是 `ET_EXEC`，`app-pie` 和 `libprovider.so` 都是 `ET_DYN`。

对两个预期为 `ET_DYN` 的文件，继续对照 `PT_INTERP`（程序头回显中的 `INTERP`）和动态表 `FLAGS_1` 中的 `PIE` 标记。先记下实际出现的条目，再结合各自的构建命令判断哪个是 PIE，哪个是共享库。普通的 `app-exec` 也可能带 `INTERP`，可用它验证解释器信息与 PIE 标记各自提供了什么证据。

最后给三个链接产物各写一句判断，列出构建选项、ELF `Type` 以及支持判断的附加证据。下一部分再用这个 `libprovider.so` 实验动态链接和进程加载。

本节字段和命令选项可对照 [ELF gABI 重定位](https://gabi.xinuos.com/elf/06-reloc.html)、[GNU objdump](https://sourceware.org/binutils/docs/binutils/objdump.html)、[GCC 代码生成选项](https://gcc.gnu.org/onlinedocs/gcc/Code-Gen-Options.html)和 [GCC 链接选项](https://gcc.gnu.org/onlinedocs/gcc/Link-Options.html)。
