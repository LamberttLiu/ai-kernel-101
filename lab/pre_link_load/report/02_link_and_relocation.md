---
creat_time: 2026-11-29
last_edit_time: 2026-12-09
description: 用两个目标文件追踪跨文件符号引用，观察链接器如何修补指令和数据。
---
# 第 2 部分：链接与重定位

在 [第1部分](01_obj_from_src_to_elf.md)，我们已经能在一个 `.o` 里找到变量和函数的位置。这一部分把程序拆成两个 `.o`，看看链接器怎样让一个文件用到另一个文件里的变量和函数。

实验命令使用 Linux 上的 GCC 和 GNU Binutils。下面先分析已有回显，后续步骤按实际回显核对。

## 知识前置

Linux 加载 ELF 可执行文件时，会按程序头中的 `PT_LOAD` 将文件中的节（section）映射到进程虚拟内存中。下面先看后续分析最常涉及的两个节 `.text` 和 `.data`：

```text
Process virtual memory

Lower addresses
       |
       v
+-----------------------+
| PT_LOAD (R E)         |
|   .text               |  <===== machine instructions of functions
+-----------------------+
       ...
+-----------------------+
| PT_LOAD (RW)          |
|   .data               |  <====== initialized global / static variables
+-----------------------+
       |
       v
Higher addresses
```

- **`.text`**：位于可读、可执行（`R E`）的 `PT_LOAD` 映射段中，用于存放函数的机器指令。
- **`.data`**：位于可读、可写（`RW`）的 `PT_LOAD` 映射段中，用于存放已初始化的全局变量和静态变量（包括指针变量），其初值直接来自 ELF 文件。

## 准备两个源文件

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

`link_main.c` 里有两个外部变量声明，都在其他源文件中定义：

- `int *bias_ptr = &bias;`。这行代码要把 `bias` 的地址存进 `bias_ptr`。单独编译 `link_main.c` 时，编译器知道要给指针留出空间，也知道里面应该存 `bias` 的地址。`bias` 定义在 `provider.c`，两个 `.o` 在链接时链接器才能确定 `bias` 的地址并把它填进去。
- `add_bias()` 是同样的问题。`link_main.c` 里有一个调用，函数实现在 `provider.c`。链接器要把这条调用指令指向 `add_bias`。

从仓库根目录按顺序执行本节命令。先把源码复制到构建目录，再在该目录中编译和分析产物。

```bash
workdir="lab/pre_link_load/results/link_test"
mkdir -p "$workdir"
cp lab/pre_link_load/src/link_main.c lab/pre_link_load/src/provider.c "$workdir/"
cd "$workdir"
```

## 先看定义和引用

```bash
gcc -O0 -fno-pie -fno-common -c link_main.c -o main.o
gcc -O0 -fno-pie -fno-common -c provider.c -o provider.o
```

先用 `readelf -W -s` 查两个目标文件的符号表，确认 `bias` 和 `add_bias` 分别在哪里引用、在哪里定义。

```bash
$ readelf -W -s main.o provider.o

File: main.o

Symbol table '.symtab' contains 7 entries:
   Num:    Value          Size Type    Bind   Vis      Ndx Name
     0: 0000000000000000     0 NOTYPE  LOCAL  DEFAULT  UND 
     1: 0000000000000000     0 FILE    LOCAL  DEFAULT  ABS link_main.c
     2: 0000000000000000     0 SECTION LOCAL  DEFAULT    1 .text
     3: 0000000000000000     8 OBJECT  GLOBAL DEFAULT    3 bias_ptr
     4: 0000000000000000     0 NOTYPE  GLOBAL DEFAULT  UND bias             <=== 注：这里没有定义
     5: 0000000000000000    34 FUNC    GLOBAL DEFAULT    1 main
     6: 0000000000000000     0 NOTYPE  GLOBAL DEFAULT  UND add_bias         <=== 注：这里没有定义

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

- 先看 `bias`。它在 `main.o` 中标为 `UND`，表示本文件需要用到它，定义需要到别处找。`provider.o` 里有同名的全局变量 `bias`。
- `add_bias` 也是如此，在 `main.o` 里是 `UND`，在 `provider.o` 里是已定义的函数。链接器按名字把引用和定义对应起来。表里的 `Num` 是各张符号表独立的编号。

接下来先找 **留给 `bias_ptr` 的空间**。展开节表：

```bash
$ readelf -W -S main.o
There are 14 section headers, starting at offset 0x2a0:

Section Headers:
  [Nr] Name              Type            Address          Off    Size   ES Flg Lk Inf Al
  [ 0]                   NULL            0000000000000000 000000 000000 00      0   0  0
  [ 1] .text             PROGBITS        0000000000000000 000040 000022 00  AX  0   0  1   <=== 注：main, add_bias 对应这里
  [ 2] .rela.text        RELA            0000000000000000 0001c8 000030 18   I 11   1  8
  [ 3] .data             PROGBITS        0000000000000000 000068 000008 00  WA  0   0  8   <=== 注：bias_ptr 对应这里
  [ 4] .rela.data        RELA            0000000000000000 0001f8 000018 18   I 11   3  8
  [ 5] .bss              NOBITS          0000000000000000 000070 000000 00  WA  0   0  1
  [ 6] .comment          PROGBITS        0000000000000000 000070 00002e 01  MS  0   0  1
  [ 7] .note.GNU-stack   PROGBITS        0000000000000000 00009e 000000 00      0   0  1
  [ 8] .note.gnu.property NOTE           0000000000000000 0000a0 000020 00   A  0   0  8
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

`main.o` 的符号表中 `bias_ptr` 的 `Ndx = 3` 对应 `.data`，`Value = 0x0` 表示它从节开头起占 8 字节（`Size = 8`）。从节表中显示，`.data` 从文件偏移 `0x68` 开始，所以这 8 字节也从 `main.o` 的 `0x68` 开始。链接时要存进这块空间的是 `bias` 的地址。用同样的方法还能找到 `main`，它从 `.text` 的开头开始。

节表中的重定位记录：

- `.rela.data` 是数据节 `.data` 的对应 **重定位区**，看 `Inf = 3` 指向 `.data` 即可说明，所以查指针要看 `.rela.data`。
- `.rela.text` 相应的是 `.text` 的 **重定位区**, `Inf = 1` 指向 `.text`。

这两个重定位节都通过 `Lk = 11` 关联本文件的符号表 `.symtab `。用节大小除以每条记录的大小 `ES = 0x18`，可知它们分别有 1 条和 2 条记录。 这也进一步和符号表的关联对应上了。

> [!NOTE] 
> 这里节表中的 `Size` 和 `ES`（Entry Size，单条记录占用的字节数）都是省略了 `0x` 前缀的十六进制数。每条 `RELA` 记录占 `0x18`（24）字节，按 `Size / ES` 计算：`.rela.data` 的 `Size = 0x18`（24 字节），对应 `0x18 / 0x18 = 1` 条；`.rela.text` 的 `Size = 0x30`（48 字节），对应 `0x30 / 0x18 = 2` 条。
 
下一步查 `provider.o` 的节表，找出 **`bias` 本身在哪里**，同时定位 `add_bias` 的函数实现。

```bash
$ readelf -W -S provider.o
There are 13 section headers, starting at offset 0x2f0:

Section Headers:
  [Nr] Name              Type            Address          Off    Size   ES Flg Lk Inf Al
  [ 0]                   NULL            0000000000000000 000000 000000 00      0   0  0
  [ 1] .text             PROGBITS        0000000000000000 000040 000034 00  AX  0   0  1  <=== 注：add_bias 对应这里
  [ 2] .rela.text        RELA            0000000000000000 0001f0 000060 18   I 10   1  8
  [ 3] .data             PROGBITS        0000000000000000 000074 000004 00  WA  0   0  4  <=== 注：bias 对应这里
  [ 4] .bss              NOBITS          0000000000000000 000078 000004 00  WA  0   0  4
  [ 5] .comment          PROGBITS        0000000000000000 000078 00002e 01  MS  0   0  1
  [ 6] .note.GNU-stack   PROGBITS        0000000000000000 0000a6 000000 00      0   0  1
  [ 7] .note.gnu.property NOTE           0000000000000000 0000a8 000020 00   A  0   0  8
  [ 8] .eh_frame         PROGBITS        0000000000000000 0000c8 000058 00   A  0   0  8
  [ 9] .rela.eh_frame    RELA            0000000000000000 000250 000030 18   I 10   8  8
  [10] .symtab           SYMTAB          0000000000000000 000120 0000a8 18     11   4  8
  [11] .strtab           STRTAB          0000000000000000 0001c8 000024 00      0   0  1
  [12] .shstrtab         STRTAB          0000000000000000 000280 00006c 00      0   0  1
Key to Flags:
  W (write), A (alloc), X (execute), M (merge), S (strings), I (info),
  L (link order), O (extra OS processing required), G (group), T (TLS),
  C (compressed), x (unknown), o (OS specific), E (exclude),
  D (mbind), l (large), p (processor specific)
```

对照 `provider.o` 的符号表（`.symtab`）和上面这张节表，按 `Ndx`（所在节）、`Value`（节内偏移）和节表的 `Off`（节在文件中的起始偏移），定位出两个定义在文件里的准确位置：

1. **定位变量 `bias`**：
   - 符号表第 4 项给出 `Ndx = 3`、`Value = 0x0`、`Size = 4`。
   - `Ndx = 3` 对应节表的 `[3] .data`；`Value = 0x0` 表示它在 `.data` 开头（节内偏移为 0），占 4 字节（即 `int bias = 7;`）。
   - 节表显示 `.data` 的文件偏移 `Off = 0x74`，所以 `bias` 存放在 `provider.o` 文件偏移 `0x74 + 0x0 = 0x74` 起的 4 字节里。
2. **定位函数 `add_bias`**：
   - 符号表第 6 项给出 `Ndx = 1`、`Value = 0x1f`、`Size = 21`。
   - `Ndx = 1` 对应节表的 `[1] .text`；`Value = 0x1f`（31 字节）表示它并不是从 `.text` 开头放起的，而是排在占 31 字节的 `update_scratch` 后面，自身机器指令占 21 字节。
   - 节表显示 `.text` 的文件偏移 `Off = 0x40`，加上节内偏移 `0x1f`，可知 `add_bias` 的机器指令从 `provider.o` 文件偏移 `0x40 + 0x1f = 0x5f` 开始，共占 21 字节。

回到 `bias_ptr = &bias`，现在“引用方”和“定义方”两处位置都找到了：
- `main.o` 的 `.data` 开头留了 8 字节（文件偏移 `0x68`）准备存 `bias` 的地址，而 `provider.o` 的 `.data` 开头占了 4 字节（文件偏移 `0x74`）存着 `bias` 本身（初值为 `7`）。
- 函数调用也是同理，`main.o` 在 `.text` 里留了调用空位，等着链接后指向 `provider.o` 里的 `add_bias` 指令。

接下来检查 `main.o` 留给链接器的重定位记录。在 `.rela.data` 里核对要修补的位置是不是 `.data` 开头（`Offset = 0x0`），要找的变量是不是 `bias`。函数调用也按这个思路查，在 `.rela.text` 里找引用 `add_bias` 的记录，再对照反汇编，看它对应 `main` 里的哪条调用指令。

```text
           main.o (引用方)                             provider.o (定义方)

+----------------------------------------+
| .rela.data (Off: 0x1f8, 1 entry)       |  <-- 下一步核对:
+----------------------------------------+      Offset=0x0 是否修补 bias_ptr? 引用的是否是 bias?
                    |
                    | Inf=3 (修补 .data)
                    v
+----------------------------------------+         +----------------------------------------+
| .data (Off: 0x68, Size: 0x08 = 8B)     |         | .data (Off: 0x74, Size: 0x04 = 4B)     |
|   +0x00 (Off 0x68, 8B, full):          |         |   +0x00 (Off 0x74, 4B, full):          |
|     bias_ptr = [ ???????? ]  --------->|-------->|---> bias = 7                           |
+----------------------------------------+         +----------------------------------------+

+----------------------------------------+         +----------------------------------------+
| .text (Off: 0x40, Size: 0x22 = 34B)    |         | .text (Off: 0x40, Size: 0x34 = 52B)    |
|   +0x00 (Off 0x40, 34B, full): main()  |         |   +0x00 (Off 0x40, 31B):               |
|   `- inside main(): call [ ???? ] ---->|---------|--+  update_scratch()                   |
|      (no add_bias body; it is UND)     |         |  |  +0x1f (Off 0x5f, 21B): (31+21=52B) |
+----------------------------------------+         |  +---> add_bias()                      |
                    ^                              +----------------------------------------+
                    | Inf=1 (修补 .text)
                    |
+----------------------------------------+
| .rela.text (Off: 0x1c8, 2 entries)     |  <-- 下一步核对:
+----------------------------------------+      找引用 add_bias 的记录 + 对照反汇编定位 call 指令
```

接下来用两条命令把 `main.o` 里的“待修补清单”和“代码里的空位”对照起来：

```bash
readelf -W -r main.o
objdump -d -r main.o
```

- `readelf -W -r`：列出**全局重定位清单**，说明各个节里有哪些偏移要修补、各引用了哪个符号。
- `objdump -d -r`：反汇编 `.text`，把代码节的重定位记录直接贴到**对应的机器指令下面**，看清要改的是哪几个字节。

## 先看全局重定位清单

```bash
$ readelf -W -r main.o

Relocation section '.rela.text' at offset 0x1c8 contains 2 entries:
    Offset             Info             Type               Symbol's Value  Symbol's Name + Addend
0000000000000009  0000000600000004 R_X86_64_PLT32         0000000000000000 add_bias - 4
0000000000000012  0000000300000002 R_X86_64_PC32          0000000000000000 bias_ptr - 4

Relocation section '.rela.data' at offset 0x1f8 contains 1 entry:
    Offset             Info             Type               Symbol's Value  Symbol's Name + Addend
0000000000000000  0000000400000001 R_X86_64_64            0000000000000000 bias + 0

Relocation section '.rela.eh_frame' at offset 0x210 contains 1 entry:
    Offset             Info             Type               Symbol's Value  Symbol's Name + Addend
0000000000000020  0000000200000002 R_X86_64_PC32          0000000000000000 .text + 0
```

> [!TIP]
> **怎么读 `readelf -W -r` 的字段**
>
> | 字段 | 含义与读取方法 |
> | --- | --- |
> | `Offset` | 要修补的字节在目标节内的偏移（目标节由该重定位节的 `Inf` 指定）。加上目标节的 `Off`，就是文件偏移。 |
> | `Info` | 把“符号索引”和“重定位类型”打包在一个 64 位数里：高 32 位是 `.symtab` 索引（如 `00000006` → 第 6 项 `add_bias`），低 32 位是类型编号（如 `00000004` → `R_X86_64_PLT32`）。 |
> | `Type` | 怎么算、写几字节。这里 `R_X86_64_64` 写入 8 字节绝对地址；`R_X86_64_PLT32` / `R_X86_64_PC32` 写入 4 字节相对位移。 |
> | `Symbol's Value` | 被引用符号在**本文件** `.symtab` 里的 `Value`。`add_bias`、`bias` 是 `UND` 显示 `0`；`bias_ptr` 定义在 `.data` 开头，节内偏移也是 `0`。 |
> | `Symbol's Name + Addend` | 目标符号名 + 显式加数（`RELA` 条目自带的修正值）。 |

把清单里的记录逐条对回源码：

1. **`.rela.data`（1 条，`Inf = 3` 修补 `.data`）**：
   - `Offset = 0x0`（文件偏移 `0x68 + 0x0 = 0x68`），类型 `R_X86_64_64`，引用 `bias + 0`。
   - 对应 `int *bias_ptr = &bias;`：链接器要把 `bias` 的 8 字节地址填进 `.data` 开头（即 `bias_ptr` 占用的 8 字节）。
2. **`.rela.text`（2 条，`Inf = 1` 修补 `.text`）**：
   - `Offset = 0x9`（文件偏移 `0x40 + 0x9 = 0x49`），类型 `R_X86_64_PLT32`，引用 `add_bias - 4`，对应调用 `add_bias()`。
   - `Offset = 0x12`（文件偏移 `0x40 + 0x12 = 0x52`），类型 `R_X86_64_PC32`，引用 `bias_ptr - 4`，对应读取指针 `bias_ptr`。
3. **`.rela.eh_frame`（1 条）**：用于关联栈展开信息与 `.text`，不涉及源码里的业务引用，先忽略即可。

把上面字段拆解和 4 条记录在 `main.o` 里的对应关系画成图：

```text
1. 单条 RELA 记录的字段拆解（以 .rela.text 第 1 条为例）：

  Target (要修补的位置)       RELA entry (readelf -W -r)               .symtab (Lk=11) & 源码
+------------------------+    +----------------------------------+    +---------------------------+
| [1] .text (Off=0x40)   |    | Offset: 0x09  (Inf=1 -> .text)   |    | .symtab (Lk=11)           |
|  +0x09 (file 0x49, 4B) |<---|--- Off 0x40 + 0x09 = 0x49        |    |                           |
|  slot: [ ???? ] (4B)   |    | Info:   00000006_00000004        |    |                           |
+------------------------+    |  |- hi 32b: 6 (sym index) -------|--->| [6] add_bias (UND, Val=0) |
                              |  `- lo 32b: 4 (PLT32, write 4B)  |    |     + Addend (-4)         |
                              | Addend: -4                       |    |     => C: add_bias()      |
                              +----------------------------------+    +---------------------------+

2. main.o 全部 4 条重定位记录总览：

  Target Section (待修补位置)   Relocation Table (main.o)              .symtab (Lk=11) & 源码语义
+---------------------------+   +----------------------------------+   +----------------------------------+
| [1] .text (Off=0x40, 34B) |   | .rela.text (Off=0x1c8, Inf=1)    |   | .symtab (Lk=11)                  |
|  +0x09 (file 0x49, 4B) <--|---|--- 0x09 | sym=6 | PLT32(4B) | -4-|-->| [6] add_bias (UND) -> add_bias() |
|  +0x12 (file 0x52, 4B) <--|---|--- 0x12 | sym=3 | PC32(4B)  | -4-|-->| [3] bias_ptr (Ndx=3, Val=0)      |
+---------------------------+   +----------------------------------+   |     => C: read ptr (*bias_ptr)   |
                                                                       +--------+-------------------------+
              +-----------------------------------------------------------------+
              |  Ndx=3 -> .data + 0x00 (defined in main.o, still needs &bias)
              v
+---------------------------+   +----------------------------------+   +----------------------------------+
| [3] .data (Off=0x68, 8B)  |   | .rela.data (Off=0x1f8, Inf=3)    |   | .symtab (Lk=11)                  |
|  +0x00 (file 0x68, 8B) <--|---|--- 0x00 | sym=4 | 64(8B)    | +0-|-->| [4] bias (UND, Val=0)            |
|  (slot of bias_ptr)       |   +----------------------------------+   |     => C: int *bias_ptr = &bias  |
+---------------------------+                                          +----------------------------------+

+---------------------------+   +----------------------------------+   +----------------------------------+
| [9] .eh_frame (Off=0xc0)  |   | .rela.eh_frame (Off=0x210, Inf=9)|   | .symtab (Lk=11)                  |
|  +0x20 (file 0xe0, 4B) <--|---|--- 0x20 | sym=2 | PC32(4B)  | +0-|-->| [2] .text (Ndx=1, Val=0)         |
|  (Size=56B, unwind info)  |   +----------------------------------+   |     => stack unwind (ignore)     |
+---------------------------+                                          +----------------------------------+
```

## 再对照具体机器指令

```bash
$ objdump -d -r main.o

main.o:     file format elf64-x86-64


Disassembly of section .text:

0000000000000000 <main>:
   0:   f3 0f 1e fa             endbr64
   4:   55                      push   %rbp
   5:   48 89 e5                mov    %rsp,%rbp
   8:   e8 00 00 00 00          call   d <main+0xd>
                        9: R_X86_64_PLT32       add_bias-0x4
   d:   89 c2                   mov    %eax,%edx
   f:   48 8b 05 00 00 00 00    mov    0x0(%rip),%rax        # 16 <main+0x16>
                        12: R_X86_64_PC32       bias_ptr-0x4
  16:   8b 00                   mov    (%rax),%eax
  18:   39 c2                   cmp    %eax,%edx
  1a:   0f 95 c0                setne  %al
  1d:   0f b6 c0                movzbl %al,%eax
  20:   5d                      pop    %rbp
  21:   c3                      ret
```

> [!TIP]
> **怎么读 `objdump -d -r` 的排版与 `-0x4`**
>
> - 每条指令最左边的数字（如 `8:`、`f:`）是指令在 `.text` 内的起始偏移，中间是机器码字节，右边是汇编。加上 `-r` 后，需要重定位的指令下方会紧跟一行缩进的重定位记录（如 `9:`、`12:`），正好指明“从哪一字节开始填”。
> - **为什么占位字节写成 `00 00 00 00`、`call` 却显示 `call d`？** 因为此时位移还未填写（值为 `0`），反汇编器按“下一条指令地址 `0xd` + 位移 `0`”算出目标就是 `0xd`。
> - **为什么 `Addend` 都是 `-0x4`？** 在 x86-64 上，CPU 执行 `call` 或 `%rip` 相对寻址时，基准点不是 4 字节空位的起点（`0x9`、`0x12`），而是**下一条指令的起点**（`0xd`、`0x16`）。待填字节的起点比基准点早 4 字节，所以记录里用 `-0x4` 抵消这段距离。

结合反汇编，源码 `return add_bias() == *bias_ptr ? 0 : 1;` 在指令层面的修补逻辑就很清楚了：

1. **调用 `add_bias()`（`0x8` 处的 `call`）**：
   - 指令占 5 字节：`e8` 是 `call` 操作码，后面的 `00 00 00 00` 从 `.text + 0x9` 开始，对应重定位行 `9: R_X86_64_PLT32 add_bias-0x4`。链接后这 4 字节会被改成到 `add_bias` 的相对跳转位移。
2. **读取 `*bias_ptr`（`0xf` 和 `0x16` 两条 `mov`）**：
   - 第 1 步（`0xf` 处 `48 8b 05 00 00 00 00`）：先读出指针变量 `bias_ptr` 自己存的值（即 `&bias`），放进 `%rax`。前 3 字节是指令编码，后 4 个 `00` 从 `.text + 0x12` 开始，由 `12: R_X86_64_PC32 bias_ptr-0x4` 修补。
   - 第 2 步（`0x16` 处 `8b 00`）：`mov (%rax),%eax` 按 `%rax` 里的地址再读一次内存，取出 `bias` 的值 `7`。这条指令本身不需要重定位，它依赖前一步先找对 `bias_ptr`，以及 `.data + 0x0` 先填好 `&bias`。

**小结**：源码里实际对应 3 处业务重定位——`add_bias()` 占 1 处（`.text + 0x9`），`*bias_ptr` 需要两级配合（`.text + 0x12` 找到 `bias_ptr`，`.data + 0x0` 让 `bias_ptr` 指向 `bias`）。其中 `bias_ptr` 已经定义在 `main.o` 里，而 `add_bias` 和 `bias` 还是 `UND`。所以下一步如果不传 `provider.o` 直接链接，也只会卡在缺失 `add_bias` 和 `bias` 的这两处上。

## 对照链接失败与成功

先只用 `main.o` 链接，再加上 `provider.o` 重试。两次都用 `-no-pie`，这样可以直接对照少了定义时会发生什么。

```bash
gcc -no-pie main.o -o app-missing
printf 'incomplete link exit status: %s\n' "$?"

gcc -no-pie main.o provider.o -o app-exec
./app-exec
printf 'program exit status: %s\n' "$?"
```

```bash
$ gcc -no-pie main.o -o app-missing
/usr/bin/ld: main.o: in function `main':
link_main.c:(.text+0x9): undefined reference to `add_bias'
/usr/bin/ld: main.o:(.data+0x0): undefined reference to `bias'
collect2: error: ld returned 1 exit status

$ printf 'incomplete link exit status: %s\n' "$?"
incomplete link exit status: 1
```

只给 `main.o`，链接器在两个地方找不到目标。报错里的 `.text + 0x9` 正是上一节 `call` 中等着填入位移的位置，缺的是 `add_bias`。`.data + 0x0` 是给 `bias_ptr` 留的 8 字节，缺的是要取地址的变量 `bias`。`bias_ptr` 自己已经定义在 `main.o` 里，所以指向 `bias_ptr` 的那条重定位没有报未定义。退出码 `1` 是这次链接命令的退出状态。

```bash
$ gcc -no-pie main.o provider.o -o app-exec
$ ./app-exec
$ printf 'program exit status: %s\n' "$?"
program exit status: 0
```

加上 `provider.o` 后，链接器找到了 `add_bias` 和 `bias` 的定义，生成了 `app-exec`。程序运行后返回 `0`，对应源码里 `add_bias()` 和 `*bias_ptr` 相等的分支。接下来看生成的文件，确认这几处引用在链接后都指向哪里。

```bash
objdump -d --disassemble=main app-exec
readelf -W -s app-exec
readelf -W -r app-exec
```

```bash
$ objdump -d --disassemble=main app-exec

app-exec:     file format elf64-x86-64


Disassembly of section .init:

Disassembly of section .text:

0000000000401106 <main>:
  401106:       f3 0f 1e fa             endbr64
  40110a:       55                      push   %rbp
  40110b:       48 89 e5                mov    %rsp,%rbp
  40110e:       e8 34 00 00 00          call   401147 <add_bias>
  401113:       89 c2                   mov    %eax,%edx
  401115:       48 8b 05 f4 2e 00 00    mov    0x2ef4(%rip),%rax        # 404010 <bias_ptr>
  40111c:       8b 00                   mov    (%rax),%eax
  40111e:       39 c2                   cmp    %eax,%edx
  401120:       0f 95 c0                setne  %al
  401123:       0f b6 c0                movzbl %al,%eax
  401126:       5d                      pop    %rbp
  401127:       c3                      ret

Disassembly of section .fini:
```

上一节 `main.o` 里的两条指令用 `00 00 00 00` 给位移留了位置。现在 `call` 的位移填成了 `0x34`，从下一条指令的地址 `0x401113` 加上这个位移，就到 `0x401147 <add_bias>`。读取 `bias_ptr` 的 `mov` 也一样，从下一条指令的地址 `0x40111c` 加上 `0x2ef4`，就到 `0x404010 <bias_ptr>`。后面那条 `mov (%rax),%eax` 再沿着指针读出 `bias`。

```bash
$ readelf -W -s app-exec

Symbol table '.dynsym' contains 3 entries:
   Num:    Value          Size Type    Bind   Vis      Ndx Name
     0: 0000000000000000     0 NOTYPE  LOCAL  DEFAULT  UND 
     1: 0000000000000000     0 FUNC    GLOBAL DEFAULT  UND __libc_start_main@GLIBC_2.34 (2)
     2: 0000000000000000     0 NOTYPE  WEAK   DEFAULT  UND __gmon_start__

Symbol table '.symtab' contains 39 entries:
   Num:    Value          Size Type    Bind   Vis      Ndx Name
     0: 0000000000000000     0 NOTYPE  LOCAL  DEFAULT  UND 
     1: 0000000000000000     0 FILE    LOCAL  DEFAULT  ABS crt1.o
     2: 000000000040038c    32 OBJECT  LOCAL  DEFAULT    4 __abi_tag
     3: 0000000000000000     0 FILE    LOCAL  DEFAULT  ABS crtstuff.c
     4: 0000000000401060     0 FUNC    LOCAL  DEFAULT   12 deregister_tm_clones
     5: 0000000000401090     0 FUNC    LOCAL  DEFAULT   12 register_tm_clones
     6: 00000000004010d0     0 FUNC    LOCAL  DEFAULT   12 __do_global_dtors_aux
     7: 000000000040401c     1 OBJECT  LOCAL  DEFAULT   23 completed.0
     8: 0000000000403e40     0 OBJECT  LOCAL  DEFAULT   18 __do_global_dtors_aux_fini_array_entry
     9: 0000000000401100     0 FUNC    LOCAL  DEFAULT   12 frame_dummy
    10: 0000000000403e38     0 OBJECT  LOCAL  DEFAULT   17 __frame_dummy_init_array_entry
    11: 0000000000000000     0 FILE    LOCAL  DEFAULT  ABS link_main.c
    12: 0000000000000000     0 FILE    LOCAL  DEFAULT  ABS provider.c
    13: 0000000000401128    31 FUNC    LOCAL  DEFAULT   12 update_scratch
    14: 0000000000000000     0 FILE    LOCAL  DEFAULT  ABS crtstuff.c
    15: 00000000004020d8     0 OBJECT  LOCAL  DEFAULT   16 __FRAME_END__
    16: 0000000000000000     0 FILE    LOCAL  DEFAULT  ABS 
    17: 0000000000403e48     0 OBJECT  LOCAL  DEFAULT   19 _DYNAMIC
    18: 0000000000402004     0 NOTYPE  LOCAL  DEFAULT   15 __GNU_EH_FRAME_HDR
    19: 0000000000403fe8     0 OBJECT  LOCAL  DEFAULT   21 _GLOBAL_OFFSET_TABLE_
    20: 0000000000404010     8 OBJECT  GLOBAL DEFAULT   22 bias_ptr
    21: 0000000000000000     0 FUNC    GLOBAL DEFAULT  UND __libc_start_main@GLIBC_2.34
    22: 0000000000404000     0 NOTYPE  WEAK   DEFAULT   22 data_start
    23: 000000000040401c     0 NOTYPE  GLOBAL DEFAULT   22 _edata
    24: 000000000040115c     0 FUNC    GLOBAL HIDDEN    13 _fini
    25: 0000000000404000     0 NOTYPE  GLOBAL DEFAULT   22 __data_start
    26: 0000000000000000     0 NOTYPE  WEAK   DEFAULT  UND __gmon_start__
    27: 0000000000401147    21 FUNC    GLOBAL DEFAULT   12 add_bias
    28: 0000000000404008     0 OBJECT  GLOBAL HIDDEN    22 __dso_handle
    29: 0000000000402000     4 OBJECT  GLOBAL DEFAULT   14 _IO_stdin_used
    30: 0000000000404028     0 NOTYPE  GLOBAL DEFAULT   23 _end
    31: 0000000000401050     5 FUNC    GLOBAL HIDDEN    12 _dl_relocate_static_pie
    32: 0000000000401020    38 FUNC    GLOBAL DEFAULT   12 _start
    33: 0000000000404018     4 OBJECT  GLOBAL DEFAULT   22 bias
    34: 000000000040401c     0 NOTYPE  GLOBAL DEFAULT   23 __bss_start
    35: 0000000000401106    34 FUNC    GLOBAL DEFAULT   12 main
    36: 0000000000404020     4 OBJECT  GLOBAL DEFAULT   23 scratch
    37: 0000000000404020     0 OBJECT  GLOBAL HIDDEN    22 __TMC_END__
    38: 0000000000401000     0 FUNC    GLOBAL HIDDEN    11 _init
```

符号表给出的地址和反汇编对得上。`add_bias` 在 `0x401147`，`bias_ptr` 在 `0x404010`，`bias` 在 `0x404018`。再核对本地 `app-exec` 的文件字节，`bias_ptr` 占用的 8 字节是 `18 40 40 00 00 00 00 00`，按小端读正好是 `0x404018`。这就把 `bias_ptr = &bias` 也对上了。

```bash
$ readelf -W -r app-exec

Relocation section '.rela.dyn' at offset 0x478 contains 2 entries:
    Offset             Info             Type               Symbol's Value  Symbol's Name + Addend
0000000000403fd8  0000000100000006 R_X86_64_GLOB_DAT      0000000000000000 __libc_start_main@GLIBC_2.34 + 0
0000000000403fe0  0000000200000006 R_X86_64_GLOB_DAT      0000000000000000 __gmon_start__ + 0

```

`app-exec` 还留了两条动态重定位，分别指向 `__libc_start_main` 和 `__gmon_start__`，由运行时的动态链接器处理。我们追踪的三处引用都已经在生成 `app-exec` 时处理完毕。两条指令的位移已经填好，`bias_ptr` 也已经存入了 `bias` 的地址。

# 参考链接

重定位字段和反汇编选项可对照 [ELF gABI 重定位](https://gabi.xinuos.com/elf/06-reloc.html)和 [GNU objdump](https://sourceware.org/binutils/docs/binutils/objdump.html)。

[第 3 部分](03_elf_executable_pie_and_shared_library.md)继续使用这组源码和 `app-exec`，对比普通可执行文件、PIE 和共享库。
