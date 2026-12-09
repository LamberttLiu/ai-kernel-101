---
creat_time: 2026-12-06
last_edit_time: 2026-12-09
description: 用同一组 C 源码观察共享库依赖、进程加载和动态重定位，再回看 Ascend C Hello World。
---

# 第 4 部分：从链接到运行

[01](01_obj_from_src_to_elf.md) 从节表和符号表定位了文件字节。[03](03_elf_executable_pie_and_shared_library.md) 用同一组 C 源码生成了 `app-pie` 和 `libprovider.so`。这里沿用 03 的源码与产物，换一种链接方式：构建 `app-shared`，让它在运行时使用 `libprovider.so`。第一阶段约 2 小时，第二阶段约 4 小时，对应学习计划第 3 周。

第一阶段的命令在 Linux 上执行，运行回显待记录。第二阶段可先用已有的 NPU 构建报告复盘。有原始产物时，再复查相应字段。

## 第 1 阶段：共享库怎样进入进程？

### 构建带共享库依赖的 PIE

从仓库根目录执行。直接复用 03 的 `main.pie.o` 和 `libprovider.so`，把本次产物放在单独的目录。

```bash
workdir="lab/pre_link_load/results/dynamic_load"
mkdir -p "$workdir"
cp lab/pre_link_load/results/link_test/{main.pie.o,libprovider.so,app-pie} "$workdir/"
cd "$workdir"

gcc -pie main.pie.o -L. -lprovider -Wl,-rpath,'$ORIGIN' -o app-shared
```

如果缺少这些产物，先在同一个 Linux 环境里按 [03 的构建步骤](03_elf_executable_pie_and_shared_library.md#显式控制代码生成和链接)重新生成。

> [!TIP]
> `-L.` 让构建时的链接器在当前目录查找库，`-lprovider` 指定参与链接的库。这里的 `-Wl,-rpath,'$ORIGIN'` 把搜索路径写入输出文件，供运行时的动态链接器使用。单引号保留字面量 `$ORIGIN`，运行时它会展开成可执行文件所在目录。

### 核对程序声明了什么依赖

```bash
readelf -W -d app-pie app-shared
readelf -W -l app-shared
```

- 在动态表里对比两个程序的 `NEEDED`。预期 `app-shared` 新增 `libprovider.so`，同时在 `RUNPATH` 或 `RPATH` 看见 `$ORIGIN`。03 中的 `app-pie` 在构建时直接链接了 `provider.pie.o`，可以用它做对照。
- 在程序头的 `INTERP` 下记录解释器路径。Linux 启动这个动态链接程序时，会把控制交给该路径指定的动态链接器。依赖名与库的搜索位置可继续从动态表和运行日志核对。

### 观察运行时实际找到了哪份库

下面用 glibc 动态链接器的 `LD_DEBUG` 记录搜索、重定位和符号绑定。先保存完整日志，再筛选相关行。

```bash
LD_DEBUG=libs,reloc,bindings ./app-shared 2> loader.log
printf 'program exit status: %s\n' "$?"
grep -E 'libprovider\.so|binding.*(add_bias|bias)' loader.log
```

记录实际找到的 `libprovider.so` 路径及程序退出状态。若看到 `add_bias` 或 `bias` 的绑定记录，把引用方和提供定义的文件记在同一行。这样就能把 `NEEDED` 中声明的依赖与运行时实际使用的库对上。

### 对照动态符号和剩余重定位

```bash
readelf -W -s app-shared libprovider.so
readelf -W --dyn-syms app-shared libprovider.so
readelf -W -r app-pie app-shared
```

1. 从 `--dyn-syms` 的回显找 `add_bias` 和 `bias`。比较同一个名字在 `app-shared` 与 `libprovider.so` 中的 `Ndx`，再在 `-s` 的回显中按表名区分 `.dynsym` 和 `.symtab`。动态链接用的是动态符号表 `.dynsym`。
2. 对照两个可执行文件的重定位回显，优先找 `app-shared` 中涉及 `bias` 或 `add_bias` 的记录。记录 `Offset`、类型和符号，再回到上一节的运行日志。这里的动态重定位 `Offset` 是 ELF 虚拟地址，读取 PIE 进程的实际地址时还需考虑装载基址。

[02](02_link_and_relocation.md) 的 `main.o` 记录了需要修补的跨文件引用。现在看的是链接后的 `app-shared`，它仍保留依赖名和需要运行时处理的动态重定位。各取一条证据，说明构建时链接器写入了什么，以及运行时动态链接器处理了什么。

### 把 `.bss` 对应到加载段

01 里 `.bss` 的类型是 `NOBITS`。这次 `scratch` 定义在共享库里，所以查看 `libprovider.so` 的节表和程序头。

```bash
readelf -W -S libprovider.so
readelf -W -l libprovider.so
```

先在节表确认 `.bss` 的类型和大小，再沿 `Section to Segment mapping` 找到包含它的可写 `LOAD` 段。记下该段的 `FileSiz` 与 `MemSiz`，算出差值。这个差值是整个加载段末尾需要补零的范围，可能包含对齐填充。节表用于查找 `.bss`，加载器根据 `PT_LOAD` 建立映射。

## 第 2 阶段：回到 Ascend C Hello World

先用已有的 [NPU 构建报告](../../hello_world/report/npu-build-hello-world-analysis.md) 核对自己的判断。复查原始产物时，从云端仓库根目录执行以下命令。原始产物不可用时，可以引用该报告中的命令与回显，并标明证据来自那次实验。

### 从构建动作找到外层 ELF

```bash
build=lab/hello_world/results/npu-build/build
obj="$build/CMakeFiles/demo.dir/hello_world.cpp.o"
demo="$build/demo"

cat "$build/CMakeFiles/demo.dir/link.txt"
readelf -h "$obj" "$demo"
readelf -W -l "$demo"
readelf -W -d "$demo"
```

先从构建日志分别找出生成 `.o` 和生成 `demo` 的两次毕昇调用，用 `link.txt` 核对链接输入。再给每个产物记录外层 ELF 的 `Type` 与 `Machine`。对 `demo`，像 03 判断 `app-pie` 一样，核对 `FLAGS_1` 的 `PIE`，再记录 `INTERP` 和直接 `NEEDED` 依赖。

### 沿指针初始化的重定位定位内嵌节

```bash
readelf -W -S "$obj" "$demo"
readelf -W -s -C "$obj"
readelf -W -r "$obj"
readelf -W -x .aicore_binary "$obj" | head -n 8
readelf -W -x .aicore_binary "$demo" | head -n 8
```

1. 在 `.o` 的符号表找到 `fatbinDataPtr` 和 `fatbinDataLength`。像 01 定位 `bias` 一样，用 `Ndx` 找所在节，再用 `Value` 找节内位置。
2. 像 02 追 `bias_ptr` 一样，用节表里的 `Inf` 和重定位的 `Offset` 定位对 `fatbinDataPtr` 指针槽的修补记录，并查看它引用的符号或节。
3. 对照 `.o` 与 `demo` 中 `.aicore_binary` 的 `Off`、`Size` 和起始字节。要断定两份产物的整节内容是否一致，使用已有报告中的整节摘要，或另行提取后比较。外层的 `Machine` 描述外层 ELF，内嵌节的起始 magic 可作为进一步解析内层格式的线索。

最后用一页记录串起构建命令、外层 ELF 类型、Host 的共享库依赖及 Device 数据在文件中的位置。把静态读取的证据与已有的 NPU 运行回显分别标注，便于回查每个结论来自哪条命令。

- [Linux ld.so 手册](https://man7.org/linux/man-pages/man8/ld.so.8.html)
- [ELF gABI 程序头与加载段](https://gabi.xinuos.com/elf/08-pheader.html)
- [GNU readelf 手册](https://sourceware.org/binutils/docs/binutils/readelf.html)
