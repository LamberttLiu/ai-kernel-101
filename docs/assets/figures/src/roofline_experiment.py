"""Figures 1–5 of the FP32 Add Roofline report. Only uses published measurements."""
import csv
from statistics import median

from theme import ROOT, INK, SKY, RED, GRAY, LINE, BLUE_LIGHT, RED_LIGHT, canvas, save, text
from matplotlib.ticker import NullLocator

DATA = ROOT / "lab/roofline/data"
OPS = ("copy", "add", "triad")
COLORS = (INK, SKY, RED)
R = [1, 8, 16, 32, 64, 128, 256, 512]
RUNS = ("first", "repeat")


def rows(file, **filters):
    with (DATA / (file + ".csv")).open(encoding="utf-8") as f:
        return [r for r in csv.DictReader(f)
                if all(r[k] == str(v) for k, v in filters.items())]


def values(file, metric="gb_s", **filters):
    return [float(r[metric]) for r in rows(file, **filters)]


def average(a, b):
    return [(x+y)/2 for x, y in zip(a, b, strict=True)]


def pair(file, metric="gb_s", **filters):
    return [values(file, metric, run=run, **filters) for run in RUNS]


def reference(samples):
    # Take the highest median of paired three-point windows passing in both runs.
    valid = []
    for i in range(len(samples[0])-2):
        windows = [run[i:i+3] for run in samples]
        if all(max(v)-min(v) <= .05*median(v) for v in windows):
            valid.append(median(map(median, windows)))
    return max(valid)


def calibration():
    copy = pair("round4", stage="extended")
    add = pair("round4", "gflop_s", stage="calibrate", op="add")
    return copy, add, reference(copy), reference(add)


def panel(fig, page, x, width, title, xlabel, ylim, ylabel, *, y=290, h=560):
    text(page, x, y-86, title, 31, weight="bold")
    a = fig.add_axes((x/1920, (1080-y-h)/1080, width/1920, h/1080))
    a.spines[["right", "top"]].set_visible(False)
    a.spines[["left", "bottom"]].set_color(GRAY)
    a.set_axisbelow(True)
    a.grid(axis="y", color=LINE, lw=1)
    a.tick_params(labelsize=17, colors=GRAY, length=4, pad=8)
    a.set_ylim(*ylim)
    a.set_ylabel(ylabel, fontsize=18, color=GRAY, labelpad=10)
    a.set_xlabel(xlabel, fontsize=18, color=GRAY, labelpad=10)
    return a


def legend(a, **kw):
    a.legend(frameon=False, fontsize=17, handlelength=1.8, **kw)


def line(a, x, y, j, name):
    a.plot(x, y, color=COLORS[j], lw=2.8, marker=("s","o","^")[j],
           mfc="white" if j != 1 else SKY, ms=10, mew=2.2, label=name)


def logx(a, ticks, labels=None):
    a.set_xscale("log", base=2)
    a.set_xticks(ticks, labels or list(map(str, ticks)))
    a.xaxis.set_minor_locator(NullLocator())


def note(page, s):
    text(page, 960, 967, s, 25, GRAY, ha="center")


def address():
    f, page = canvas("工作集规模与地址复用", "Effective bandwidth by input size and address reuse")
    a = panel(f, page, 150, 745, "固定地址的有效带宽", "单输入大小 (MiB)", (0, 3500), "GB/s")
    b = panel(f, page, 1090, 750, "轮换地址后的带宽降幅", "单输入大小 (MiB)", (0, 80), "降幅 (%)")
    sizes = [1, 4, 16, 64, 256, 512]
    logx(a, sizes)
    for j, op in enumerate(OPS):
        v = average(*pair("round2-bandwidth", op=op, series="size"))
        line(a, sizes, v, j, op.title())
        drops = [[100*(1-r/fixed) for fixed, r in zip(run[::2], run[1::2])]
                 for run in pair("round2-bandwidth", op=op, series="rotation")]
        centers = [i+(j-1)*.25 for i in range(3)]
        bars = b.bar(centers, average(*drops), .21, color=COLORS[j], label=op.title())
        b.bar_label(bars, fmt="%.1f", padding=5, fontsize=16, color=INK)
    b.set_xticks(range(3), ["16", "64", "256"])
    legend(a, loc="upper right")
    legend(b, loc="upper right")
    note(page, "40 个逻辑任务 · 单缓冲 · 两次独立测量取均值，降幅按同一进程的固定地址基线计算")
    return f


def parallel():
    f, page = canvas("并行度与双缓冲的收益", "Scaling with logical blocks and buffer count")
    a = panel(f, page, 150, 740, "单缓冲的有效带宽", "逻辑任务数", (0, 1200), "GB/s")
    b = panel(f, page, 1080, 760, "40 个任务下的耗时", "算子", (0, 960), "µs")
    ticks = [1,2,4,8,16,20,40]
    logx(a, ticks)
    for j, op in enumerate(OPS):
        line(a, ticks, average(*pair("round3-workers", op=op)), j, op.title())
    for j in range(2):
        t = average(*pair("round3-buffers", "median_us", buffers=j+1))
        bars = b.bar([i+.18*(2*j-1) for i in range(3)], t, .33,
                     color=(INK,SKY)[j], label=["单缓冲","双缓冲"][j])
        b.bar_label(bars, fmt="%.1f", padding=6, fontsize=17)
    b.set_xticks(range(3), [op.title() for op in OPS])
    legend(a, loc="upper left")
    legend(b, loc="upper center", ncol=2)
    note(page, "单输入 256 MiB · 每块 2048 个元素 · 两次独立测量取均值，双缓冲收益按同一子集计算")
    return f


def calibrate():
    copy, add, B, P = calibration()
    f, page = canvas("从连续三点确定经验参考值", "Calibrating Copy bandwidth and single-chain Add throughput")
    a = panel(f, page, 150, 740, "扩展 Copy 扫描", "单输入大小 (MiB)", (915, 997), "GB/s")
    b = panel(f, page, 1090, 740, "256 MiB 向量加法", "片上重复次数 R", (0, 1420), "GFLOP/s")
    sizes = list(range(256,1537,256))
    a.set_xticks(sizes)
    logx(b, R)
    for ax, xs, samples, ref, lo, hi in [(a,sizes,copy,B,768,1280),(b,R,add,P,128,512)]:
        ax.axvspan(lo,hi,color=BLUE_LIGHT)
        ax.axhline(ref,color=RED,lw=2,ls="--")
        for j, v in enumerate(samples):
            line(ax,xs,v,j,["首次","复测"][j])
        ax.text(.03,.94,f"参考值  {ref:.2f}",transform=ax.transAxes,fontsize=19,color=RED,va="top")
        legend(ax,loc="lower right",ncol=2)
    note(page, "阴影为通过两次 5% 判据的代表窗口 · Copy 有两个并列最高窗口 · 加法两次测量几乎重合")
    return f


def roofline():
    _, add, B, P = calibration()
    f, page = canvas("FP32 向量加法的经验 Roofline", "Logical traffic model and measured throughput on Ascend910_9362")
    a = panel(f,page,165,1575,"单链加法吞吐","计算强度 (FLOP/Byte)",(50,2100),"GFLOP/s")
    a.set_yscale("log",base=2)
    ticks = [64,128,256,512,1024,2048]
    a.set_yticks(ticks,list(map(str,ticks)))
    logx(a,[2**i for i in range(-4,7)],["1/16","1/8","1/4","1/2","1","2","4","8","16","32","64"])
    a.set_xlim(.057,72)
    a.axvline(P/B,color=GRAY,lw=1.4,ls=":")
    a.plot([.057,P/B,72],[.057*B,P,P],color=RED,lw=2.8,ls="--",label="冻结模型")
    line(a,[r/12 for r in R],average(*add),1,"256 MiB 校准")
    val = average(*pair("round4","gflop_s",stage="validate"))
    a.scatter([1/12,64/12],val,s=325,marker="D",edgecolor=INK,linewidth=2.5,
              facecolor="none",zorder=6,label="384 MiB 验证")
    a.text(P/B,1550,"I* = 1.242",ha="center",fontsize=18,color=INK)
    a.text(61,1380,f"P = {P:.2f} GFLOP/s",ha="right",fontsize=18,color=RED)
    a.text(.083,285,f"B = {B:.2f} GB/s",color=RED,fontsize=18)
    for x,y,s,dx,dy in [(1/12,val[0],"R = 1",40,-10),(64/12,val[1],"R = 64",25,-56),
                         (16/12,median(v[2] for v in add),"R = 16",15,-68)]:
        a.annotate(s,(x,y),xytext=(dx,dy),textcoords="offset points",fontsize=18,
                   arrowprops=dict(arrowstyle="-",color=GRAY,shrinkB=12))
    legend(a,loc="lower right")
    note(page, "双对数坐标 · 实测点为两次测量均值 · 参考线由 Copy 有效带宽和单链加法吞吐确定")
    return f


def residual():
    _, add, B, P = calibration()
    f, page = canvas("模型在转折点附近低估了耗时", "Signed timing error on calibration and held-out inputs")
    a = panel(f,page,155,885,"256 MiB 校准点回看","片上重复次数 R",(-15,50),"耗时偏差 (%)")
    b = panel(f,page,1230,600,"384 MiB 独立验证","片上重复次数 R",(-12,12),"耗时偏差 (%)")
    # Each residual uses the measured event time, not an average throughput.
    logx(a,R)
    a.axvspan(8,32,color=RED_LIGHT)
    a.axvline(12*P/B,ls=":",lw=1.6,color=GRAY)
    for ax in (a,b):
        ax.axhline(0,lw=1.4,color=INK)
    errors = [[100*(min(P,B*r/12)/p-1) for r,p in zip(R,v)] for v in add]
    e = average(*errors)
    line(a,R,e,1,"")
    for x,y in zip(R,e):
        a.annotate(f"{y:+.1f}" if abs(y)>.05 else "0.0",(x,y),xytext=(0,13),
                   textcoords="offset points",ha="center",fontsize=16)
    for j,v in enumerate(pair("round4","error_pct",stage="validate")):
        bars=b.bar([i+.18*(2*j-1) for i in range(2)],v,.32,color=[INK,SKY][j],label=["首次","复测"][j])
        b.bar_label(bars,fmt="%+.2f",fontsize=17,padding=6)
    b.set_xticks([0,1],["1","64"])
    legend(b,loc="upper left",ncol=2)
    note(page, "偏差 = (实测耗时 − 预测耗时) / 预测耗时 · 正值表示实际更慢 · 左图取两次偏差的均值，左右纵轴范围不同")
    return f


def render(draw, script):
    save(draw(), script)
