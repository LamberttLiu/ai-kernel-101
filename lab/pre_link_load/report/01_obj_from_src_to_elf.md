---
creat_time: 2026-11-26
last_edit_time: 2026-12-11
description: 使用 C 语言文件编译成目标文件，使用 ELF 工具分析节表、符号表。
---

# 主线概要

开始第 1 部分之前，先看整个 `pre_link_load` 系列（[01](01_obj_from_src_to_elf.md) → [02](02_link_and_relocation.md) → [03](03_elf_executable_pie_and_shared_library.md) → [04](04_from_link_to_load.md)）各自解决什么问题，知道每一步在整条链条中的位置：

```text
01 单个 .o 文件 (ET_REL)
   └─ 解决: 文件内部怎么用 节表 + 符号表 找到代码/数据字节 (Off + Value)
        │
        ▼  (单独编译一个 .o 时，还不知道别的 .o 在哪，也不知道最终内存地址)
02 链接与重定位 (多个 .o -> ET_EXEC)
   └─ 解决: 链接器合并多个 .o 的节、排定虚拟地址，并按 .rela.* 回填指令与数据空位
        │
        ▼  (普通可执行文件把地址固定死；若要随机化地址或做成共享库，怎么办？)
03 普通可执行 / PIE / .so (ET_EXEC vs ET_DYN)
   └─ 解决: 区分代码生成 (-fPIE/-fPIC) 与链接 (-no-pie/-pie/-shared)，认识位置无关代码
        │
        ▼  (依赖 .so 时，部分地址要到程序启动加载时才能确定)
04 从链接到运行 -> 复盘 Ascend C Hello World
   └─ 解决: 看懂内核加载 PT_LOAD 与动态链接器接力，最后把这套方法直接用于 NPU 构建产物
```

# 第 1 部分：从 C 源码读到 ELF

用一个最简单的 C 语言程序 `main.c` 做普通 Linux C 对照。

- 第 1 阶段先把构建拆开，认出每份产物。
- 第 2 阶段在同一份源码里增加数据和函数，练习从符号定位到文件字节。

## 第 1 阶段：哪一步产生了 `.o`？

`main.c` 示例代码：

```C
#define EXIT_CODE 0

int main(void)
{
    return EXIT_CODE;
}
```

从 Linux shell 进入仓库根目录。先预测下面哪一行会首次产生 ELF，哪一行之后才有可以启动的程序。逐行执行并保留回显。

```bash
workdir="lab/pre_link_load/results/compile_test"
mkdir -p $workdir

cp lab/pre_link_load/src/main.c "$workdir/"
cd "$workdir"

gcc -E main.c -o main.i						      # 预编译
gcc -O0 -fno-pie -S main.i -o main.s		# 编译
gcc -c main.s -o main.o						      # 汇编

# 开始有回显
gcc -### -no-pie main.o -o app-exec
gcc -no-pie main.o -o app-exec				  # 链接成可执行文件
./app-exec									            # 执行可执行文件
echo "$?"
```

### 预编译（Precompiling）

| 命令           | 观察什么                                           |
| -------------- | -------------------------------------------------- |
| `cat main.i` | 找 `return` 那一行，对照源码里的 `EXIT_CODE`。 |

回显：

```c
# 0 "main.c"
# 0 "<built-in>"
# 0 "<command-line>"
# 1 "/usr/include/stdc-predef.h" 1 3 4
# 0 "<command-line>" 2
# 1 "main.c"

int main(void)
{
    return 0;		// 
}
```

### 编译（Compilation）

| 命令           | 观察什么                                                 |
| -------------- | -------------------------------------------------------- |
| `cat main.s` | 找 `main` 标签和返回前的指令。能认出函数的位置就够了。 |

```asm
	.file	"main.c"
	.text
	.globl	main
	.type	main, @function
main:
.LFB0:
	.cfi_startproc
	endbr64
	pushq	%rbp
	.cfi_def_cfa_offset 16
	.cfi_offset 6, -16
	movq	%rsp, %rbp
	.cfi_def_cfa_register 6
	movl	$0, %eax
	popq	%rbp
	.cfi_def_cfa 7, 8
	ret
	.cfi_endproc
.LFE0:
	.size	main, .-main
	.ident	"GCC: (Ubuntu 13.3.0-6ubuntu2~24.04.1) 13.3.0"
	.section	.note.GNU-stack,"",@progbits
	.section	.note.gnu.property,"a"
	.align 8
	.long	1f - 0f
	.long	4f - 1f
	.long	5
0:
	.string	"GNU"
1:
	.align 8
	.long	0xc0000002
	.long	3f - 2f
2:
	.long	0x3
3:
	.align 8
4:
```

### 汇编（Assembly）

| 命令                                   | 观察什么                                           |
| -------------------------------------- | -------------------------------------------------- |
| `file main.i main.s main.o app-exec` | 按文件内容粗分文本、可重定位目标文件和可执行文件。 |

```bash
$ file main.i main.s main.o app-exec
main.i:   C source, ASCII text
main.s:   assembler source, ASCII text
main.o:   ELF 64-bit LSB relocatable, x86-64, version 1 (SYSV), not stripped
app-exec: ELF 64-bit LSB executable, x86-64, version 1 (SYSV), dynamically linked, interpreter /lib64/ld-linux-x86-64.so.2, BuildID[sha1]=0a28ef6ff40a6ab8f17e1efd2fad6e5db7e003d1, for GNU/Linux 3.2.0, not stripped
```

### 链接（Link）

| 命令                           | 观察什么                                                                                                                                                       |
| ------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `readelf -h main.o app-exec` | 抄下两份文件的 `Magic`、`Class`、`Data`、`Type`、`Machine`。`Magic` 前四字节 `7f 45 4c 46` 标识 ELF，`Type` 说明它在构建和运行中扮演什么角色。 |

```bash
$ readelf -h main.o app-exec

File: main.o
ELF Header:
  Magic:   7f 45 4c 46 02 01 01 00 00 00 00 00 00 00 00 00 
  Class:                             ELF64
  Data:                              2's complement, little endian
  Version:                           1 (current)
  OS/ABI:                            UNIX - System V
  ABI Version:                       0
  Type:                              REL (Relocatable file)
  Machine:                           Advanced Micro Devices X86-64
  Version:                           0x1
  Entry point address:               0x0
  Start of program headers:          0 (bytes into file)
  Start of section headers:          456 (bytes into file)
  Flags:                             0x0
  Size of this header:               64 (bytes)
  Size of program headers:           0 (bytes)
  Number of program headers:         0
  Size of section headers:           64 (bytes)
  Number of section headers:         12
  Section header string table index: 11

File: app-exec
ELF Header:
  Magic:   7f 45 4c 46 02 01 01 00 00 00 00 00 00 00 00 00 
  Class:                             ELF64
  Data:                              2's complement, little endian
  Version:                           1 (current)
  OS/ABI:                            UNIX - System V
  ABI Version:                       0
  Type:                              EXEC (Executable file)
  Machine:                           Advanced Micro Devices X86-64
  Version:                           0x1
  Entry point address:               0x401020
  Start of program headers:          64 (bytes into file)
  Start of section headers:          13816 (bytes into file)
  Flags:                             0x0
  Size of this header:               64 (bytes)
  Size of program headers:           56 (bytes)
  Number of program headers:         13
  Size of section headers:           64 (bytes)
  Number of section headers:         28
  Section header string table index: 27
```

其中：`gcc -###` 打印准备执行的子命令。

```bash
$ gcc -### -no-pie main.o -o app-exec
Using built-in specs.
COLLECT_GCC=gcc
COLLECT_LTO_WRAPPER=/usr/libexec/gcc/x86_64-linux-gnu/13/lto-wrapper
OFFLOAD_TARGET_NAMES=nvptx-none:amdgcn-amdhsa
OFFLOAD_TARGET_DEFAULT=1
Target: x86_64-linux-gnu
Configured with: ../src/configure -v --with-pkgversion='Ubuntu 13.3.0-6ubuntu2~24.04.1' --with-bugurl=file:///usr/share/doc/gcc-13/README.Bugs --enable-languages=c,ada,c++,go,d,fortran,objc,obj-c++,m2 --prefix=/usr --with-gcc-major-version-only --program-suffix=-13 --program-prefix=x86_64-linux-gnu- --enable-shared --enable-linker-build-id --libexecdir=/usr/libexec --without-included-gettext --enable-threads=posix --libdir=/usr/lib --enable-nls --enable-bootstrap --enable-clocale=gnu --enable-libstdcxx-debug --enable-libstdcxx-time=yes --with-default-libstdcxx-abi=new --enable-libstdcxx-backtrace --enable-gnu-unique-object --disable-vtable-verify --enable-plugin --enable-default-pie --with-system-zlib --enable-libphobos-checking=release --with-target-system-zlib=auto --enable-objc-gc=auto --enable-multiarch --disable-werror --enable-cet --with-arch-32=i686 --with-abi=m64 --with-multilib-list=m32,m64,mx32 --enable-multilib --with-tune=generic --enable-offload-targets=nvptx-none=/build/gcc-13-EldibY/gcc-13-13.3.0/debian/tmp-nvptx/usr,amdgcn-amdhsa=/build/gcc-13-EldibY/gcc-13-13.3.0/debian/tmp-gcn/usr --enable-offload-defaulted --without-cuda-driver --enable-checking=release --build=x86_64-linux-gnu --host=x86_64-linux-gnu --target=x86_64-linux-gnu --with-build-config=bootstrap-lto-lean --enable-link-serialization=2
Thread model: posix
Supported LTO compression algorithms: zlib zstd
gcc version 13.3.0 (Ubuntu 13.3.0-6ubuntu2~24.04.1)
COMPILER_PATH=/usr/libexec/gcc/x86_64-linux-gnu/13/:/usr/libexec/gcc/x86_64-linux-gnu/13/:/usr/libexec/gcc/x86_64-linux-gnu/:/usr/lib/gcc/x86_64-linux-gnu/13/:/usr/lib/gcc/x86_64-linux-gnu/
LIBRARY_PATH=/usr/lib/gcc/x86_64-linux-gnu/13/:/usr/lib/gcc/x86_64-linux-gnu/13/../../../x86_64-linux-gnu/:/usr/lib/gcc/x86_64-linux-gnu/13/../../../../lib/:/lib/x86_64-linux-gnu/:/lib/../lib/:/usr/lib/x86_64-linux-gnu/:/usr/lib/../lib/:/usr/lib/gcc/x86_64-linux-gnu/13/../../../:/lib/:/usr/lib/
COLLECT_GCC_OPTIONS='-no-pie' '-o' 'app-exec' '-mtune=generic' '-march=x86-64' '-dumpdir' 'app-exec.'
 /usr/libexec/gcc/x86_64-linux-gnu/13/collect2 -plugin /usr/libexec/gcc/x86_64-linux-gnu/13/liblto_plugin.so "-plugin-opt=/usr/libexec/gcc/x86_64-linux-gnu/13/lto-wrapper" "-plugin-opt=-fresolution=/tmp/cc8j7C05.res" "-plugin-opt=-pass-through=-lgcc" "-plugin-opt=-pass-through=-lgcc_s" "-plugin-opt=-pass-through=-lc" "-plugin-opt=-pass-through=-lgcc" "-plugin-opt=-pass-through=-lgcc_s" --build-id --eh-frame-hdr -m elf_x86_64 "--hash-style=gnu" --as-needed -dynamic-linker /lib64/ld-linux-x86-64.so.2 -z relro -o app-exec /usr/lib/gcc/x86_64-linux-gnu/13/../../../x86_64-linux-gnu/crt1.o /usr/lib/gcc/x86_64-linux-gnu/13/../../../x86_64-linux-gnu/crti.o /usr/lib/gcc/x86_64-linux-gnu/13/crtbegin.o -L/usr/lib/gcc/x86_64-linux-gnu/13 -L/usr/lib/gcc/x86_64-linux-gnu/13/../../../x86_64-linux-gnu -L/usr/lib/gcc/x86_64-linux-gnu/13/../../../../lib -L/lib/x86_64-linux-gnu -L/lib/../lib -L/usr/lib/x86_64-linux-gnu -L/usr/lib/../lib -L/usr/lib/gcc/x86_64-linux-gnu/13/../../.. main.o -lgcc --push-state --as-needed -lgcc_s --pop-state -lc -lgcc --push-state --as-needed -lgcc_s --pop-state /usr/lib/gcc/x86_64-linux-gnu/13/crtend.o /usr/lib/gcc/x86_64-linux-gnu/13/../../../x86_64-linux-gnu/crtn.o
COLLECT_GCC_OPTIONS='-no-pie' '-o' 'app-exec' '-mtune=generic' '-march=x86-64' '-dumpdir' 'app-exec.'
```

可以在对应回显里找 `collect2` 或链接器，以及输入的 `main.o` 和输出的 `app-exec`。

实际链接由下一条 `gcc` 命令完成。这里显式使用 `-fno-pie` 和 `-no-pie`，便于观察 `ET_REL` 与 `ET_EXEC` 的区别。退出状态预计为 `0`，程序本身没有终端输出。

### 再对照日常写法

```bash
gcc -### -O0 -fno-pie -c main.c -o direct.o
gcc -O0 -fno-pie -c main.c -o direct.o
readelf -h direct.o
```

这次的 `-c` 从 C 源码开始，包含预处理、编译和汇编。它在链接前停下。前面从 `main.s` 开始的 `-c` 只需要汇编。最后对 `direct.o` 分析：

```bash
$ readelf -h direct.o 
ELF Header:
  Magic:   7f 45 4c 46 02 01 01 00 00 00 00 00 00 00 00 00 
  Class:                             ELF64
  Data:                              2's complement, little endian
  Version:                           1 (current)
  OS/ABI:                            UNIX - System V
  ABI Version:                       0
  Type:                              REL (Relocatable file)
  Machine:                           Advanced Micro Devices X86-64
  Version:                           0x1
  Entry point address:               0x0
  Start of program headers:          0 (bytes into file)
  Start of section headers:          456 (bytes into file)
  Flags:                             0x0
  Size of this header:               64 (bytes)
  Size of program headers:           0 (bytes)
  Number of program headers:         0
  Size of section headers:           64 (bytes)
  Number of section headers:         12
  Section header string table index: 11
```

把两次执行的输入和输出画在一张图上：

```mermaid
flowchart LR
    C["main.c"] -->|预处理| I["main.i"]
    I -->|编译| S["main.s"]
    S -->|汇编| O["main.o"]
    C -->|一次执行到汇编结束| D["direct.o"]
```

 `Type` 解释为什么两次都得到可重定位目标文件。

```bash
$ readelf -h main.o | grep Type
  Type:                              REL (Relocatable file)
$ readelf -h direct.o | grep Type
  Type:                              REL (Relocatable file)
```

```bash
$ cmp main.o direct.o
```

无回显，表示二者完全相同。ELF 的 REL 即是 `ET_REL`，表示这两个文件都可以作为后续链接的输入。

## 第 2 阶段：从符号找到 `.data` 中的字节

第 1 阶段只编译了一个空壳 `main` 函数，认出了 `.o` 是 `ET_REL` 可重定位目标文件。第 2 阶段在 `main.c` 中加入全局数据与辅助函数，把观察重点从“文件是什么类型”推进到“ELF 文件内部如何用节表和符号表组织代码与数据，并把一个符号一路定位到文件里的原始字节”。

更新后的 `main.c` 如下：

```c
int bias = 7;
int scratch;

static void add_bias(void)
{
    scratch += bias;
}

int main(void)
{
    add_bias();
    return scratch == 7 ? 0 : 1;
}
```

与第 1 阶段相比，这里新增了三个代表不同存放方式的元素：

- 已显式初始化的全局变量 `int bias = 7;`（非零初值）；
- 未显式初始化的全局变量 `int scratch;`；
- 仅在本文件内可见的 `static` 辅助函数 `add_bias`，由 `main` 调用并读写这两个变量。

新建实验目录，把更新后的 `main.c` 复制过去并进入该目录：

```bash
workdir="lab/pre_link_load/results/elf_test"
mkdir -p $workdir

cp lab/pre_link_load/src/main.c "$workdir/"
cd "$workdir"
```

### 编译成目标文件

```bash
gcc -O0 -fno-pie -fno-common -c main.c -o sections.o
```

其中 `-O0 -fno-pie -c` 与第 1 阶段保持一致；这里额外加上 `-fno-common`，让未显式初始化的全局变量 `scratch` 直接落入 `.bss` 节（而不是归入待合并的 `COMMON` 块）。

接下来使用 `readelf` 检查 `sections.o` 的内部结构。本阶段会用到以下参数：

> [!TIP]
> `readelf` 常用参数含义：
>
> - `-h`（`--file-header`）显示 ELF 文件头，可查看文件类型、字节序以及节表的起始偏移与条目数。
> - `-W`（`--wide`）使用宽格式输出，避免较长的表格行折行。
> - `-S`（`--section-headers`）显示节表（Section Header Table），可查看各节的编号、名称、类型、文件偏移和大小。
> - `-s`（`--symbols`）显示符号表（Symbol Table），可查看符号名称、绑定属性、节内偏移 `Value` 和所在节编号 `Ndx`。注意 `-S` 与 `-s` 的大小写。
> - `-x .data`（`--hex-dump=.data`）以十六进制打印 `.data` 节的原始字节。

先看 ELF 头信息，确定整份文件的类型、字节序和节表位置：

```bash
$ readelf -h sections.o 
ELF Header:
  Magic:   7f 45 4c 46 02 01 01 00 00 00 00 00 00 00 00 00 
  Class:                             ELF64
  Data:                              2's complement, little endian
  Version:                           1 (current)
  OS/ABI:                            UNIX - System V
  ABI Version:                       0
  Type:                              REL (Relocatable file)
  Machine:                           Advanced Micro Devices X86-64
  Version:                           0x1
  Entry point address:               0x0
  Start of program headers:          0 (bytes into file)
  Start of section headers:          760 (bytes into file)
  Flags:                             0x0
  Size of this header:               64 (bytes)
  Size of program headers:           0 (bytes)
  Number of program headers:         0
  Size of section headers:           64 (bytes)
  Number of section headers:         13
  Section header string table index: 12
```

从 ELF 头可以记下三组后面会用到的关键信息：

1. `Type` 仍是 `REL (Relocatable file)`，`Entry point address` 为 `0x0`，说明还未链接，没有程序入口；
2. `Data` 为 `little endian`（小端序），后面读取 `.data` 里的整数字节时要按小端序解读；
3. 节表从文件偏移 `760` 字节（`0x2f8`）开始，共 `13` 个节头（section header），每个 `64` 字节（`0x40`）。

### 读取节表（Section Table）

```bash
readelf -W -S sections.o
```

回显：

```bash
$ readelf -W -S sections.o
There are 13 section headers, starting at offset 0x2f8:

Section Headers:
  [Nr] Name              Type            Address          Off    Size   ES Flg Lk Inf Al
  [ 0]                   NULL            0000000000000000 000000 000000 00      0   0  0
  [ 1] .text             PROGBITS        0000000000000000 000040 00003d 00  AX  0   0  1
  [ 2] .rela.text        RELA            0000000000000000 0001f8 000060 18   I 10   1  8
  [ 3] .data             PROGBITS        0000000000000000 000080 000004 00  WA  0   0  4
  [ 4] .bss              NOBITS          0000000000000000 000084 000004 00  WA  0   0  4
  [ 5] .comment          PROGBITS        0000000000000000 000084 00002e 01  MS  0   0  1
  [ 6] .note.GNU-stack   PROGBITS        0000000000000000 0000b2 000000 00      0   0  1
  [ 7] .note.gnu.property NOTE           0000000000000000 0000b8 000020 00   A  0   0  8
  [ 8] .eh_frame         PROGBITS        0000000000000000 0000d8 000058 00   A  0   0  8
  [ 9] .rela.eh_frame    RELA            0000000000000000 000258 000030 18   I 10   8  8
  [10] .symtab           SYMTAB          0000000000000000 000130 0000a8 18     11   4  8
  [11] .strtab           STRTAB          0000000000000000 0001d8 00001e 00      0   0  1
  [12] .shstrtab         STRTAB          0000000000000000 000288 00006c 00      0   0  1
Key to Flags:
  W (write), A (alloc), X (execute), M (merge), S (strings), I (info),
  L (link order), O (extra OS processing required), G (group), T (TLS),
  C (compressed), x (unknown), o (OS specific), E (exclude),
  D (mbind), l (large), p (processor specific)
```


> [!TIP]
> **怎么读 `readelf -W -S` 的节表**
>
> 首行的 `13 section headers` 是节表条目数，包含编号为 `0` 的保留条目。`0x2f8` 是整张节表在文件中的起始偏移。表内的 `Off` 则逐行给出各节内容对应的文件偏移。
>
> | 字段 | 含义与本次回显示例 |
> | --- | --- |
> | `[Nr]` | 节表索引。符号表中数字形式的 `Ndx` 可以用它找到对应的节。例如 `Ndx=3` 指向 `.data`。 |
> | `Name` | 节名。`readelf` 从节名字符串表 `.shstrtab` 取得这些名字。 |
> | `Type` | 节的内容类型。`PROGBITS` 表示文件保存节内容，`NOBITS` 表示节可以有非零大小，但文件中没有对应的数据字节。`RELA` 是带显式加数的重定位表，`SYMTAB` 是符号表，`STRTAB` 是字符串表，`NOTE` 保存注记，`NULL` 用于保留条目。 |
> | `Address` | 节在进程映像中的起始虚拟地址。本次 `sections.o` 是可重定位目标文件，各节的 `Address` 都是 `0`，最终布局留到链接时确定。 |
> | `Off` | 节内容相对于文件开头的字节偏移，以十六进制显示。例如 `.data` 从 `0x80` 开始。对 `NOBITS`，该列只给出名义偏移。 |
> | `Size` | 节的大小，以十六进制字节数显示。`.data` 和 `.bss` 都是 `0x4` 字节，其中只有 `.data` 在文件中存放这 4 字节的内容。 |
> | `ES` | 每条记录占用的字节数（Entry Size，十六进制显示）。只有节由等长记录组成时才非零，用来配合 `Size` 算条目数。例如 `.symtab` 的 `18` 表示每条符号记录占 `0x18`（24）字节，`Size=0xa8` 除以 `0x18` 正好是 7 条；`.text`、`.data` 这类不是等长表项的节则显示 `00`。 |
> | `Flg` | 节属性。`W` 表示可写，`A` 表示在进程映像中分配空间，`X` 表示含可执行指令，`M` 表示链接时可以合并重复条目，`S` 表示含以空字符结尾的字符串，`I` 表示 `Inf` 是节表索引。其余标志见回显末尾的 `Key to Flags`。 |
> | `Lk` | 关联节的索引，具体关联由 `Type` 决定。例如 `.rela.text` 的 `10` 指向它使用的 `.symtab`，`.symtab` 的 `11` 指向保存符号名的 `.strtab`。 |
> | `Inf` | 随节类型变化的附加信息。`.rela.text` 的 `1` 指向重定位所作用的 `.text`。`.symtab` 的 `4` 则是第一条非局部符号的索引。 |
> | `Al` | 节的对齐要求，以十进制字节数显示。`.data` 的 `4` 表示要求 4 字节对齐，`0` 和 `1` 都表示无额外对齐限制。 |

节表里已经出现了存放指令的 `[1] .text`、存放已初始化数据的 `[3] .data` 和存放未显式初始化数据的 `[4] .bss`。读表时有两个关键点需要注意：

- **`Address` 全为 `0`，`Off` 才是文件里的位置**：因为 `sections.o` 尚未链接，各节还不知道将来会被加载到进程虚拟内存的什么地址，所以 `Address` 暂为 `0`；节内容在当前 `.o` 文件中的位置由 `Off` 给出。
- **`.bss` 不占文件空间**：`[4] .bss` 与 `[5] .comment` 的 `Off` 同为 `0x84`，但两者并没有重叠。`.bss` 的 `Type` 是 `NOBITS`，`Size=0x4` 只记录它将来在内存里需要预留 4 字节（默认清零），文件里不保存这 4 个零字节；从 `0x84` 开始的 `0x2e` 字节全部属于 `.comment`。

### 读取符号表（Symbol Table）

```bash
readelf -W -s sections.o
```

回显：
```bash
$ readelf -W -s sections.o

Symbol table '.symtab' contains 7 entries:
   Num:    Value          Size Type    Bind   Vis      Ndx Name
     0: 0000000000000000     0 NOTYPE  LOCAL  DEFAULT  UND 
     1: 0000000000000000     0 FILE    LOCAL  DEFAULT  ABS main.c
     2: 0000000000000000     0 SECTION LOCAL  DEFAULT    1 .text
     3: 0000000000000000    31 FUNC    LOCAL  DEFAULT    1 add_bias
     4: 0000000000000000     4 OBJECT  GLOBAL DEFAULT    3 bias
     5: 0000000000000000     4 OBJECT  GLOBAL DEFAULT    4 scratch
     6: 000000000000001f    30 FUNC    GLOBAL DEFAULT    1 main
```

> [!TIP]
> **怎么读 `readelf -W -s` 的符号表**
>
> 首行说明当前显示的是 `.symtab`，共有 7 个条目，包括编号为 `0` 的保留条目。节表中 `.symtab` 的 `Size=0xa8`，每项 `ES=0x18` 字节，两者相除正好是 7。
>
> | 字段 | 含义与本次回显示例 |
> | --- | --- |
> | `Num` | 条目在当前符号表中的索引。例如 `main` 是第 `6` 号符号。 |
> | `Value` | 符号值，以十六进制显示。在本次 `ET_REL` 目标文件中，定义在普通节中的函数或变量，其 `Value` 表示相对于所在节开头的字节偏移。`main` 的 `Ndx=1`、`Value=0x1f`，表示它从 `.text` 内偏移 `0x1f` 处开始。 |
> | `Size` | 符号关联的实体大小，本次以十进制字节数显示。`add_bias` 的函数代码占 31 字节，`bias` 和 `scratch` 各占 4 字节。`0` 可表示没有大小信息，也可用于没有对应字节范围的条目。 |
> | `Type` | 符号所代表的实体类型。`FUNC` 表示函数，`OBJECT` 表示数据对象，`SECTION` 表示节，`FILE` 记录源文件名，`NOTYPE` 表示类型未指定。 |
> | `Bind` | 绑定属性，决定链接器处理符号时的作用范围。`LOCAL` 仅在定义它的目标文件内参与符号解析，例如声明为 `static` 的 `add_bias`。`GLOBAL` 可参与不同目标文件之间的符号解析，例如 `main`、`bias` 和 `scratch`。 |
> | `Vis` | ELF 可见性属性。`DEFAULT` 表示采用默认可见性规则，仍要结合 `Bind` 来读。例如 `add_bias` 虽然显示 `DEFAULT`，其 `LOCAL` 绑定依然将它限制在当前目标文件内。 |
> | `Ndx` | 定义该符号的节索引或特殊标记。数字对应节表的 `[Nr]`，例如 `3` 对应 `.data`，`4` 对应 `.bss`。`UND` 表示未定义，本次出现在第 `0` 号保留条目中。`ABS` 表示绝对标记，本次用于记录源文件名的 `FILE` 条目。 |
> | `Name` | 显示的符号名称，例如 `add_bias`、`bias`、`main`。`SECTION` 条目显示对应的节名，如 `.text`，`FILE` 条目显示源文件名 `main.c`。 |

四个符号正好各归其位：

- **`add_bias`**（第 `3` 项）：`Ndx=1` 指向 `.text`，`Value=0x0`、`Size=31`；由于加了 `static`，它的 `Bind` 是 `LOCAL`，只在本文件内参与符号解析。
- **`main`**（第 `6` 项）：`Ndx=1` 同样在 `.text`，`Bind=GLOBAL`，`Value=0x1f`（十进制 `31`）、`Size=30`。它正好紧接在 `add_bias` 之后，两者大小之和 `0x1f + 0x1e = 0x3d`，恰好等于节表中 `.text` 的 `Size=0x3d`。
- **`bias`**（第 `4` 项）：`Ndx=3` 指向 `.data`，`Bind=GLOBAL`，`Value=0x0`、`Size=4`。
- **`scratch`**（第 `5` 项）：`Ndx=4` 指向 `.bss`，`Bind=GLOBAL`，`Value=0x0`、`Size=4`。

到这里，定位一个符号所需的信息就齐了：节表给出了**节在文件中的起点 `Off`**，符号表给出了**符号在节内的偏移 `Value`**。只要把两者相加（`Off + Value`），就能算出符号在 `.o` 文件中的字节位置。

### 读取 `bias` 的初始字节

先用这套方法核对 `bias`。符号表里 `bias` 的 `Ndx=3`、`Value=0`、`Size=4`，说明它占用 `.data` 节开头的 4 字节；节表给出 `[3] .data` 的 `Off=0x80`，因此它的初始字节从文件偏移 `0x80 + 0 = 0x80` 开始。下面直接导出 `.data` 节的内容来验证（而 `scratch` 所在的 `.bss` 是 `NOBITS` 节，文件中没有字节可导出）：

```bash
readelf -W -x .data sections.o
```

回显：
```bash
$ readelf -W -x .data sections.o

Hex dump of section '.data':
  0x00000000 07000000                            ....
```

> [!TIP]
> **怎么读 `readelf -W -x .data` 的十六进制回显**
>
> 首行 `Hex dump of section '.data'` 确认当前显示的是 `.data` 节的内容。
>
> | 回显 | 含义与本次回显示例 |
> | --- | --- |
> | `0x00000000` | 本行第一个字节的显示地址。本次 `.data` 的 `Address` 为 `0`，因此首行从 `0` 显示。要在 `sections.o` 文件中定位这 4 个字节，查节表的 `Off=0x80`。 |
> | `07000000` | 按文件中的顺序显示原始字节，每两个十六进制数字表示一个字节。拆开是 `07 00 00 00`，共 4 字节，与节表的 `Size=0x4` 一致。按 ELF 头标示的小端序将这 4 字节读成整数，得到 `bias` 的初值 `7`。 |
> | `....` | 同一组字节的字符预览。每个不可打印的字节显示为一个点。 |

上面我们靠 `readelf -S` 和 `readelf -s` 分别打印出节表与符号表，再手工算出 `bias` 的位置。但如果把 `sections.o` 看作一串连续的原始字节，工具本身（或链接器）**究竟是怎样从文件第 0 个字节出发，一步步找到某个符号（比如 `main`）对应字节的？**

下面先把 `sections.o` 的整份文件布局画出来，再顺着字段走一遍完整的查找路径。

### 重新审视 `sections.o` 的文件布局

把前面 `readelf -h` 和 `readelf -S` 读出的偏移按从低到高排成一条线，整份 `sections.o` 共有 1592 字节（`0x638`），可以分成 A～E 五个区块。其中 ELF 头（A）在最前，节头表（E）在最后，各节的数据、符号表和字符串表（B～D）排在中间（框内每一行约代表 80 字节，分隔线旁标注实际文件偏移）：

> 整份文件的大小可以直接从 ELF 头推算：`Start of section headers = 760` 字节（`0x2f8`），共有 `13` 个节头，每个节头占 `64` 字节。由于节头表位于文件末尾，文件总大小即为 `760 + 64 × 13 = 1592` 字节（`0x638`），可以用 `wc -c < sections.o` 验证。

```text
0x000  +--------------------------------------------+
       | A: ELF header (64 B, 4.02%), e_entry=0x0   |
0x040  +--------------------------------------------+
       | B: .text, .data, other sections            |
       |    and padding (240 B, 15.08%)             |
       |    main bytes @ 0x5f (= 0x40 + 0x1f)       |
0x130  +--------------------------------------------+ <--------------------+
       | C: .symtab entries @ 0x130 (168 B, 10.55%) |                      |
       |    main entry: Ndx=1, Value=0x1f           |                      |
0x1d8  +--------------------------------------------+                      |
       | D: String tables, relocations              |                      |
       |    and padding (288 B, 18.09%)             |                      |
       |                                            |                      |
       |                                            |                      |
0x2f8  +--------------------------------------------+                      |
       | E: Section header table (832 B, 52.26%)    |                      |
       |    13 section headers x 64 B               |                      |
       |    [1] .text section header: Off=0x40      |                      |
       |                                            |                      |
       |                                            |                      |
       |                                            |                      |
       |                                            |                      |
       |                                            |                      |
       |    [10] .symtab section header @ 0x578     | -- Off=0x130 --------+
       |                                            |
0x638  +--------------------------------------------+  EOF
```

| 区块 | 文件偏移范围（不含右端） | 字节数 | 文件占比 | 内容 | 数据依据 |
| --- | --- | --: | -----: | --- | --- |
| A | `0x000` 至 `0x040` | 64 | 4.02% | ELF 头 | `Size of this header` 数值 |
| B | `0x040` 至 `0x130` | 240 | 15.08% | `.text`、`.data` 等节及对齐填充 | 节表中的 `Off` 和 `Size` 推算（`0x040` 至 `0x0d8 + 0x58`） |
| C | `0x130` 至 `0x1d8` | 168 | 10.55% | 符号表 `.symtab` 的 7 条记录 | 节表中的 `Off=0x130`、`Size=0xa8` |
| D | `0x1d8` 至 `0x2f8` | 288 | 18.09% | `.strtab`、`.rela.text`、`.rela.eh_frame`、`.shstrtab` 及对齐填充 | 节表中的 `Off` 和 `Size` 推算（含 4 个节及两处对齐填充） |
| E | `0x2f8` 至 `0x638` | 832 | 52.26% | 节表（13 条节头，每条 64 字节） | `There are 13 section headers, starting at offset` |

### 沿字段查找字节

顺着前面布局图中的 `A（ELF 头）→ E（节表）→ C（符号表）→ E（节表）→ B（节内容）` 路径，下面分四步跟踪 `main` 机器码在 `sections.o` 中的实际字节位置。

#### 步骤 1：从 ELF 头（A）定位节表（E）

```text
+-------------------------------------+       +----------------------------------------------+
| A: ELF Header (0x000, 64 B)         |       | E: Section Header Table (0x2f8, 13 x 0x40 B) |
+-------------------------------------+       +----------------------------------------------+
| Start of section headers: 0x2f8     |------>| [ 0] NULL       @ 0x2f8 (+ 0 * 0x40)         |
| Size of section headers : 64 B      |       | [ 1] .text      @ 0x338 (+ 1 * 0x40)         |
| Number of headers       : 13        |       | ...                                          |
|                                     |       | [10] .symtab    @ 0x578 (+10 * 0x40)         |
|                                     |       | [12] .shstrtab  @ 0x5f8 (+12 * 0x40)         |
+-------------------------------------+       +----------------------------------------------+
```

`readelf -h sections.o` 给出节表起点 `0x2f8`（760 字节）、单条节头大小 `0x40`（64 字节）和总条目数 `13`。由此可以直接按固定步长定位任意编号为 `[Nr]` 的节头：`0x2f8 + Nr × 0x40`。

#### 步骤 2：在节表（E）找到 `.symtab` 节头，跳入符号表（C）

```text
+------------------------------------+       +------------------------------------------+
| E: Section Header [10] @ 0x578     |       | C: .symtab (0x130, 7 x 0x18 B = 0xa8 B)  |
+------------------------------------+       +------------------------------------------+
| Name: .symtab   Type: SYMTAB       |       | Num  Offset  Name                        |
| Off = 0x130                        |------>|   0  0x130   (reserved)                  |
| Size = 0xa8 (168 B)                |       |   1  0x148   main.c                      |
| ES   = 0x18 (24 B / entry)         |       |   2  0x160   .text                       |
|                                    |       |   3  0x178   add_bias                    |
|                                    |       |   4  0x190   bias                        |
|                                    |       |   5  0x1a8   scratch                     |
|                                    |       |   6  0x1c0   main                        |
+------------------------------------+       +------------------------------------------+
```

节头编号 `[Nr]` 只表示节表里的顺序，与节数据在文件中的物理先后无关。`[10] .symtab` 的节头位于文件末尾的 `0x2f8 + 10 × 0x40 = 0x578`，读出 `Off = 0x130` 与 `ES = 0x18` 后，折返至文件前部的 `0x130`，按每条 24 字节顺序读取全部 7 条符号记录。

#### 步骤 3：在符号表（C）读取 `main`，按 `Ndx` 回到节表（E）

```text
+--------------------------------------+       +--------------------------------------+
| C: .symtab Entry Num=6 @ 0x1c0       |       | E: Section Header [1] @ 0x338        |
+--------------------------------------+       +--------------------------------------+
| Name  = main (Bind: GLOBAL)          |       | Section header @ 0x2f8 + 1 * 0x40    |
| Ndx   = 1                            |------>| [ 1] .text (Type: PROGBITS)          |
| Value = 0x1f (in-section off)        |       | Off  = 0x040                         |
| Size  = 30 (0x1e B)                  |       | Size = 0x03d (61 B)                  |
+--------------------------------------+       +--------------------------------------+
```

`main` 在符号表中的索引 `Num = 6`，因此这条记录位于 `0x130 + 6 × 0x18 = 0x1c0`。符号记录本身不存机器指令，而是给出两条关键定位字段：用 `Ndx = 1` 回查节表里的 `[1] .text` 节头（`0x2f8 + 1 × 0x40 = 0x338`），并记下它在节内的偏移 `Value = 0x1f` 和大小 `30` 字节（`0x1e`）。

#### 步骤 4：合并 `.text` 起点与 `Value`，定位 `main` 机器码（B）

```text
+--------------------------+
| E: [1] .text Off = 0x40  |---+
+--------------------------+   |  +---------------------+
                               +->| 0x40 + 0x1f = 0x5f  |
+--------------------------+   |  +---------------------+
| C: main Value = 0x1f     |---+
+--------------------------+

B: .text in sections.o (Total Size: 0x3d = 61 B)

File Off:   0x40                             0x5f                           0x7d
Sec  Off:   +0x00                            +0x1f                          +0x3d
            +--------------------------------+------------------------------+
            | add_bias()                     | main()                       |
            | 31 B (0x1f)                    | 30 B (0x1e)                  |
            +--------------------------------+------------------------------+
                                             ^
                                             +--- main() machine code starts @ 0x5f
```

把 `[1] .text` 的文件起点 `Off = 0x40` 与 `main` 的节内偏移 `Value = 0x1f` 相加，得到 `main` 机器码在区块 `B` 中的起点为 `0x40 + 0x1f = 0x5f`，紧接在 `add_bias`（`0x40`～`0x5f`）之后，覆盖 `0x5f`～`0x7d`（不含右端）。注意区分两个位置：`0x1c0` 存的是 `main` 的符号表记录，`0x5f` 存的才是 `main` 的机器码。

**小结**：在这份尚未链接的 `ET_REL` 目标文件里，程序没有入口地址（`Entry point address = 0x0`），各节也没有分配运行时虚拟地址（`Address` 全为 `0`），定位任何函数或有初值的数据（`main`、`add_bias`、`bias`）都依赖上面这套 `Ndx` + `Off` + `Value` 的文件偏移算式；而未显式初始化的 `scratch` 落在 `NOBITS` 类型的 `.bss` 节，文件中不占字节，只需记录内存大小 `4` 字节。此外，节表中出现的 `[2] .rela.text`（`Type=RELA`，`Inf=1` 指向 `.text`）留待链接阶段使用——如何把跨文件引用的符号地址和重定位表补进最终指令与数据中，见[第 2 部分：链接与重定位](02_link_and_relocation.md)。

# 参考链接

- [GCC 构建阶段选项](https://gcc.gnu.org/onlinedocs/gcc/Overall-Options.html) 
-  [GCC 链接选项](https://gcc.gnu.org/onlinedocs/gcc/Link-Options.html)
-  [ELF gABI 节表](https://gabi.xinuos.com/elf/03-sheader.html) 
- [符号表](https://gabi.xinuos.com/elf/05-symtab.html)
