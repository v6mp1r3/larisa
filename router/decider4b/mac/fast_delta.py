"""Gated DeltaNet for all positions at once, so that it can be trained quickly on a Mac.

The original goes word by word:  S = g_t S;  w_t = b_t (v_t - S k_t);  S = S + w_t k_t';  y_t = S q_t.
Unrolled:  (I + M) w = b v  with  M[t,s] = b_t (g_{s+1}...g_t) (k_t . k_s) for s < t,  and  y_t = sum_{s<=t} (g_{s+1}...g_t) (q_t . k_s) w_s.
I + M is lower triangular: its diagonal blocks are inverted by doubling, the rest is solved block by block. Same result, few large steps.
"""
import mlx.core as mx
from mlx_lm.models.gated_delta import compute_g
BLOCK = 32

def solve(M, r):
    """w from (I + M) w = r. M strictly lower, [B,H,T,T], T a multiple of BLOCK. r [B,H,T,D]."""
    B, H, T, _ = M.shape; N = T // BLOCK; A = M.reshape(B, H, N, BLOCK, N, BLOCK)
    D = mx.stack([A[:, :, i, :, i, :] for i in range(N)], 2)  # diagonal blocks [B,H,N,32,32]
    X = mx.ones((B, H, N, BLOCK, 1, 1), dtype=M.dtype); b = 1
    while b < BLOCK:  # the inverse of twice as large blocks from two small ones
        n = BLOCK // (2 * b); E = D.reshape(B, H, N, n * 2, b, n * 2, b)
        C = mx.stack([E[:, :, :, 2 * i + 1, :, 2 * i, :] for i in range(n)], 3)
        P, Q = X[:, :, :, 0::2], X[:, :, :, 1::2]; L = -(Q @ C @ P)
        X = mx.concatenate([mx.concatenate([P, mx.zeros_like(P)], -1), mx.concatenate([L, Q], -1)], -2); b *= 2
    X = X[:, :, :, 0]; w = []
    for i in range(N):
        a = i * BLOCK; y = r[:, :, a:a + BLOCK]
        if i: y = y - M[:, :, a:a + BLOCK, :a] @ mx.concatenate(w, 2)
        w.append(X[:, :, i] @ y)
    return mx.concatenate(w, 2)

def update(q, k, v, a, b, A_log, dt_bias, state=None, mask=None, use_kernel=True):
    """Replaces mlx_lm's gated_delta_update. Only without a state and without a mask: whole texts, padded on the right."""
    assert state is None and mask is None
    B, T, Hk, _ = q.shape; Hv = v.shape[2]; ty = q.dtype; pad = -T % BLOCK
    g, beta = compute_g(A_log, a, dt_bias).astype(mx.float32), mx.sigmoid(b).astype(mx.float32)
    f = lambda x: x.astype(mx.float32).transpose(0, 2, 1, 3)
    q, k, v = f(q), f(k), f(v); g, beta = g.transpose(0, 2, 1), beta.transpose(0, 2, 1)
    if pad:
        z = lambda x: mx.pad(x, [(0, 0), (0, 0), (0, pad), (0, 0)]); q, k, v = z(q), z(k), z(v)
        g, beta = mx.pad(g, [(0, 0), (0, 0), (0, pad)], constant_values=1.0), mx.pad(beta, [(0, 0), (0, 0), (0, pad)])
    c = mx.cumsum(mx.log(mx.maximum(g, 1e-30)), -1); low = mx.tril(mx.ones((T + pad, T + pad), dtype=mx.bool_))
    E = mx.where(low, mx.exp(mx.minimum(c[..., :, None] - c[..., None, :], 0)), 0)
    kt = k.swapaxes(-1, -2); KK, QK = k @ kt, q @ kt
    if Hv != Hk: KK, QK = mx.repeat(KK, Hv // Hk, 1), mx.repeat(QK, Hv // Hk, 1)
    M = beta[..., None] * E * KK; M = mx.tril(M, -1)
    w = solve(M, beta[..., None] * v)
    return ((E * QK) @ w)[:, :, :T].transpose(0, 2, 1, 3).astype(ty), None
