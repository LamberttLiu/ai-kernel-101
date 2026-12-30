#include <cstdint>
#include "acl/acl.h"
#include "kernel_operator.h"
#include "tiling/platform/platform_ascendc.h"

using namespace AscendC;

enum Operation : unsigned { COPY, ADD, TRIAD, AFFINE };

// Distribute whole tiles cyclically. The last tile may be short, but every
// transfer (including the 104-element case) is a multiple of 32 bytes.
__vector__ __global__ void copy_tiles(__gm__ float *x, __gm__ float *z,
                                       unsigned n, unsigned tile, unsigned buffers)
{
    TPipe pipe;
    TQueBind<TPosition::VECIN, TPosition::VECOUT, 1> q;
    pipe.InitBuffer(q, buffers, tile * sizeof(float));
    GlobalTensor<float> src, dst;
    src.SetGlobalBuffer(x, n);
    dst.SetGlobalBuffer(z, n);
    for (unsigned i = GetBlockIdx() * tile; i < n; i += GetBlockNum() * tile) {
        unsigned len = n - i < tile ? n - i : tile;
        auto a = q.AllocTensor<float>();
        DataCopy(a, src[i], len);
        q.EnQue(a);
        auto b = q.DeQue<float>();
        DataCopy(dst[i], b, len);
        q.FreeTensor(b);
    }
}

// Each chain owns a disjoint contiguous portion of this tile. Barriers
// separate dependent vector instructions, never independent chains.
__aicore__ inline void compute(LocalTensor<float> a, LocalTensor<float> b,
                               LocalTensor<float> c, unsigned op, unsigned len,
                               unsigned rounds, unsigned chains)
{
    if (op == TRIAD) {
        Muls(c, b, 0.5f, len);
        PipeBarrier<PIPE_V>();
        Add(c, a, c, len);
        return;
    }
    unsigned span = len / chains;
    for (unsigned r = 0; r < rounds; ++r) {
        for (unsigned j = 0; j < len; j += span) {
            if (op == ADD) {
                if (r == 0) Add(c[j], a[j], b[j], span);
                else Add(c[j], c[j], b[j], span);
            } else {
                if (r == 0) Muls(c[j], a[j], 0.9990234375f, span);
                else Muls(c[j], c[j], 0.9990234375f, span);
            }
        }
        if (op == AFFINE) {
            PipeBarrier<PIPE_V>();
            for (unsigned j = 0; j < len; j += span)
                Adds(c[j], c[j], 0.0009765625f, span);
        }
        if (r + 1 < rounds) PipeBarrier<PIPE_V>();
    }
}

__vector__ __global__ void vector_tiles(__gm__ float *x, __gm__ float *y, __gm__ float *z,
                                         unsigned op, unsigned n, unsigned tile,
                                         unsigned buffers, unsigned rounds, unsigned chains)
{
    TPipe pipe;
    TQue<TPosition::VECIN, 1> qx, qy;
    TQue<TPosition::VECOUT, 1> qz;
    pipe.InitBuffer(qx, buffers, tile * sizeof(float));
    if (op != AFFINE) pipe.InitBuffer(qy, buffers, tile * sizeof(float));
    pipe.InitBuffer(qz, buffers, tile * sizeof(float));
    GlobalTensor<float> src, rhs, dst;
    src.SetGlobalBuffer(x, n);
    if (op != AFFINE) rhs.SetGlobalBuffer(y, n);
    dst.SetGlobalBuffer(z, n);

    for (unsigned i = GetBlockIdx() * tile; i < n; i += GetBlockNum() * tile) {
        unsigned len = n - i < tile ? n - i : tile;
        auto a = qx.AllocTensor<float>();
        DataCopy(a, src[i], len);
        qx.EnQue(a);
        LocalTensor<float> b;
        if (op != AFFINE) {
            b = qy.AllocTensor<float>();
            DataCopy(b, rhs[i], len);
            qy.EnQue(b);
        }
        a = qx.DeQue<float>();
        if (op != AFFINE) b = qy.DeQue<float>();
        auto c = qz.AllocTensor<float>();
        compute(a, b, c, op, len, rounds, chains);
        qz.EnQue(c);
        qx.FreeTensor(a);
        if (op != AFFINE) qy.FreeTensor(b);
        c = qz.DeQue<float>();
        DataCopy(dst[i], c, len);
        qz.FreeTensor(c);
    }
}

extern "C" int device_info(uint64_t *info)
{
    const char *soc = aclrtGetSocName();
    auto *p = soc ? platform_ascendc::PlatformAscendCManager::GetInstance(soc) : nullptr;
    if (!p || p->GetCurNpuArch() != NpuArch::DAV_2201) return -1;
    info[0] = p->GetCoreNumAiv();
    info[1] = p->GetCoreNumAic();
    p->GetCoreMemSize(platform_ascendc::CoreMemType::L2, info[2]);
    p->GetCoreMemSize(platform_ascendc::CoreMemType::UB, info[3]);
    return 0;
}

extern "C" int launch_vector(float *x, float *y, float *z, unsigned op, unsigned n,
                             unsigned tile, unsigned workers, unsigned buffers,
                             unsigned rounds, unsigned chains, aclrtStream stream)
{
    if (!x || !z || op > AFFINE || ((op == ADD || op == TRIAD) && !y) ||
        !workers || workers > 1024 || !n || n > (1u << 30) || !tile || tile > 4096 ||
        !chains || chains > 4 || tile % (8 * chains) || n % (8 * chains) ||
        !buffers || buffers > 2 || !rounds || rounds > 512 ||
        ((op == COPY || op == TRIAD) && (rounds != 1 || chains != 1))) return -1;
    if (op == COPY)
        copy_tiles<<<workers, 0, stream>>>(x, z, n, tile, buffers);
    else
        vector_tiles<<<workers, 0, stream>>>(x, y, z, op, n, tile, buffers, rounds, chains);
    return 0;
}
