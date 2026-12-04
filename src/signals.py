"""Signal extraction (every setup, ignoring position overlap) + independent outcome labelling.
Used only for research / filter discovery. Final numbers always come from engine.run()."""
import numpy as np
from numba import njit
from engine import best_line, safety_line


@njit(cache=True)
def gen_signals(o, h, l, c, atr, piv_lo, piv_hi, R, mode, wait, tol, min_touch, K, min_span, brk_atr,
                sl_buf, need_confirm, spread, start, end_, safety_gap):
    n = len(c)
    M = 200000
    s_bar = np.zeros(M, np.int64); s_dir = np.zeros(M, np.int64); s_sl = np.zeros(M)
    s_brk = np.zeros(M, np.int64); s_touch = np.zeros(M, np.int64); s_span = np.zeros(M, np.int64)
    s_slope = np.zeros(M); s_sfok = np.zeros(M, np.bool_); s_sfia = np.zeros(M, np.int64)
    s_sfy0 = np.zeros(M); s_sfsl = np.zeros(M); s_sfib = np.zeros(M, np.int64)
    s_lia = np.zeros(M, np.int64); s_ly0 = np.zeros(M); s_llast = np.zeros(M, np.int64)
    ns = 0
    yl = l; yh = -h; cl = c; ch = -c
    nlo = 0; nhi = 0
    ln_ok = np.zeros(2, np.bool_); ln_ia = np.zeros(2, np.int64); ln_sl = np.zeros(2); ln_y0 = np.zeros(2)
    ln_last = np.zeros(2, np.int64); ln_t = np.zeros(2, np.int64)
    st_ok = np.zeros(2, np.bool_); st_brk = np.zeros(2, np.int64); st_ia = np.zeros(2, np.int64)
    st_sl = np.zeros(2); st_y0 = np.zeros(2); st_last = np.zeros(2, np.int64); st_t = np.zeros(2, np.int64)
    for t in range(start, end_):
        new_lo = False; new_hi = False
        while nlo < len(piv_lo) and piv_lo[nlo] + R <= t:
            nlo += 1; new_lo = True
        while nhi < len(piv_hi) and piv_hi[nhi] + R <= t:
            nhi += 1; new_hi = True
        if new_lo:
            ok, ia, slp, tch, last = best_line(yl, cl, atr, piv_lo, nlo, K, t, tol, min_touch, min_span)
            ln_ok[0] = ok; ln_ia[0] = ia; ln_sl[0] = slp; ln_y0[0] = yl[ia] if ok else 0.0
            ln_last[0] = last; ln_t[0] = tch
        if new_hi:
            ok, ia, slp, tch, last = best_line(yh, ch, atr, piv_hi, nhi, K, t, tol, min_touch, min_span)
            ln_ok[1] = ok; ln_ia[1] = ia; ln_sl[1] = slp; ln_y0[1] = yh[ia] if ok else 0.0
            ln_last[1] = last; ln_t[1] = tch
        for side in range(2):
            if not ln_ok[side]:
                continue
            yv = ln_y0[side] + ln_sl[side] * (t - ln_ia[side])
            ccv = c[t] if side == 0 else -c[t]
            if ccv < yv - brk_atr * atr[t]:
                ln_ok[side] = False
                st_ok[side] = True; st_brk[side] = t; st_ia[side] = ln_ia[side]; st_sl[side] = ln_sl[side]
                st_y0[side] = ln_y0[side]; st_last[side] = ln_last[side]; st_t[side] = ln_t[side]
        for side in range(2):
            if not st_ok[side]:
                continue
            d = -1 if side == 0 else 1
            s = -1
            if mode == 0:
                if st_brk[side] == t:
                    s = t
                else:
                    st_ok[side] = False
            else:
                if t > st_brk[side]:
                    if t - st_brk[side] > wait:
                        st_ok[side] = False
                        continue
                    yv = st_y0[side] + st_sl[side] * (t - st_ia[side])
                    if side == 0:
                        linev = yv
                        if c[t] > linev:
                            st_ok[side] = False
                            continue
                        if h[t] >= linev - tol * atr[t] and ((c[t] < o[t]) or not need_confirm) and c[t] < linev:
                            s = t
                    else:
                        linev = -yv
                        if c[t] < linev:
                            st_ok[side] = False
                            continue
                        if l[t] <= linev + tol * atr[t] and ((c[t] > o[t]) or not need_confirm) and c[t] > linev:
                            s = t
            if s < 0:
                continue
            st_ok[side] = False
            slv = 0.0; found = False
            if d == 1:
                for k in range(nlo - 1, -1, -1):
                    p = piv_lo[k]
                    if l[p] < c[s]:
                        slv = l[p] - sl_buf * atr[s]; found = True; break
            else:
                for k in range(nhi - 1, -1, -1):
                    p = piv_hi[k]
                    if h[p] > c[s]:
                        slv = h[p] + spread + sl_buf * atr[s]; found = True; break
            if not found or s + 1 >= n or ns >= M:
                continue
            yy = l if d == 1 else -h
            sok, sia, sslope, sib = safety_line(yy, st_last[side], s, safety_gap)
            s_bar[ns] = s; s_dir[ns] = d; s_sl[ns] = slv; s_brk[ns] = st_brk[side]; s_touch[ns] = st_t[side]
            s_span[ns] = st_last[side] - st_ia[side]; s_slope[ns] = st_sl[side]
            s_sfok[ns] = sok; s_sfia[ns] = sia; s_sfy0[ns] = yy[sia]; s_sfsl[ns] = sslope; s_sfib[ns] = sib
            s_lia[ns] = st_ia[side]; s_ly0[ns] = st_y0[side]; s_llast[ns] = st_last[side]
            ns += 1
    return (s_bar[:ns], s_dir[:ns], s_sl[:ns], s_brk[:ns], s_touch[:ns], s_span[:ns], s_slope[:ns],
            s_sfok[:ns], s_sfia[:ns], s_sfy0[:ns], s_sfsl[:ns], s_sfib[:ns], s_lia[:ns], s_ly0[:ns], s_llast[:ns])


@njit(cache=True)
def label(o, h, l, c, sig_bar, sig_dir, sig_sl, spread, slip, tp_r, be_r, use_safety,
          sf_ok, sf_ia, sf_y0, sf_sl, max_bars, time_exit):
    """Independent R outcome for each signal (entry next open, swing SL, optional TP/BE/safety/time exit)."""
    m = len(sig_bar)
    out = np.full(m, np.nan)
    hold = np.zeros(m, np.int64)
    n = len(c)
    for i in range(m):
        s = sig_bar[i]; d = sig_dir[i]; t0 = s + 1
        if t0 >= n:
            continue
        if d == 1:
            ep = o[t0] + spread + slip; dist = ep - sig_sl[i]
        else:
            ep = o[t0] - slip; dist = sig_sl[i] - ep
        if dist <= 0:
            continue
        sl = sig_sl[i]; tp = ep + d * tp_r * dist if tp_r > 0 else 0.0
        be = False; pend = False; xp = np.nan
        t = t0
        while t < n:
            if pend:
                xp = o[t] - slip if d == 1 else o[t] + spread + slip
                break
            if d == 1:
                if l[t] <= sl:
                    xp = min(o[t], sl) - slip; break
                if tp > 0 and h[t] >= tp:
                    xp = max(o[t], tp); break
            else:
                if h[t] + spread >= sl:
                    xp = max(o[t] + spread, sl) + slip; break
                if tp > 0 and l[t] + spread <= tp:
                    xp = min(o[t] + spread, tp); break
            if use_safety and sf_ok[i]:
                yv = sf_y0[i] + sf_sl[i] * (t - sf_ia[i])
                ccv = c[t] if d == 1 else -c[t]
                if ccv < yv:
                    pend = True
            if time_exit > 0 and t - t0 + 1 >= time_exit:
                pend = True
            if be_r > 0 and not be:
                if d == 1 and h[t] - ep >= be_r * dist:
                    sl = max(sl, ep); be = True
                elif d == -1 and ep - (l[t] + spread) >= be_r * dist:
                    sl = min(sl, ep); be = True
            if t - t0 > max_bars:
                xp = c[t] if d == 1 else c[t] + spread; break
            t += 1
        if not np.isnan(xp):
            out[i] = d * (xp - ep) / dist
            hold[i] = t - t0
    return out, hold


@njit(cache=True)
def label_partial(o, h, l, c, sig_bar, sig_dir, sig_sl, spread, slip, tp1_r, frac, tp2_r, use_safety,
                  sf_ok, sf_ia, sf_y0, sf_sl, be_after, trail_atr, atr, max_bars):
    """Scale-out: close `frac` at tp1_r; then stop -> breakeven (if be_after); runner exits at tp2_r
    (0 = none), safety line (close), or ATR chandelier trail (trail_atr>0, from highest close)."""
    m = len(sig_bar)
    out = np.full(m, np.nan)
    hold = np.zeros(m, np.int64)
    n = len(c)
    for i in range(m):
        s = sig_bar[i]; d = sig_dir[i]; t0 = s + 1
        if t0 >= n:
            continue
        if d == 1:
            ep = o[t0] + spread + slip; dist = ep - sig_sl[i]
        else:
            ep = o[t0] - slip; dist = sig_sl[i] - ep
        if dist <= 0:
            continue
        sl = sig_sl[i]
        tp1 = ep + d * tp1_r * dist
        tp2 = ep + d * tp2_r * dist if tp2_r > 0 else 0.0
        rem = 1.0; realized = 0.0; pend = False; done = False
        ext = c[s]
        t = t0
        while t < n and not done:
            if pend:
                xp = o[t] - slip if d == 1 else o[t] + spread + slip
                realized += rem * d * (xp - ep) / dist; done = True; break
            # stop
            if d == 1 and l[t] <= sl:
                xp = min(o[t], sl) - slip; realized += rem * (xp - ep) / dist; done = True; break
            if d == -1 and h[t] + spread >= sl:
                xp = max(o[t] + spread, sl) + slip; realized += rem * (ep - xp) / dist; done = True; break
            # first target
            if rem == 1.0:
                hit1 = (d == 1 and h[t] >= tp1) or (d == -1 and l[t] + spread <= tp1)
                if hit1:
                    realized += frac * tp1_r; rem = 1.0 - frac
                    if be_after:
                        sl = ep if d == 1 else ep
                    if rem <= 1e-9:
                        done = True; break
            if rem < 1.0 and tp2 > 0:
                hit2 = (d == 1 and h[t] >= tp2) or (d == -1 and l[t] + spread <= tp2)
                if hit2:
                    realized += rem * tp2_r; done = True; break
            # close-based exits for remaining size
            if use_safety and sf_ok[i]:
                yv = sf_y0[i] + sf_sl[i] * (t - sf_ia[i])
                ccv = c[t] if d == 1 else -c[t]
                if ccv < yv:
                    pend = True
            if trail_atr > 0 and rem < 1.0:
                if d == 1:
                    ext = max(ext, c[t])
                    if c[t] < ext - trail_atr * atr[t]:
                        pend = True
                else:
                    ext = min(ext, c[t])
                    if c[t] > ext + trail_atr * atr[t]:
                        pend = True
            if t - t0 > max_bars:
                xp = c[t] if d == 1 else c[t] + spread
                realized += rem * d * (xp - ep) / dist; done = True; break
            t += 1
        if done:
            out[i] = realized
            hold[i] = t - t0
    return out, hold
