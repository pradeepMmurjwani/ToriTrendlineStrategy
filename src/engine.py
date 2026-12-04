"""Tori Three-Touchpoint Trendline Breakout — core engine (numba).

All decisions at bar t use only bars <= t. Pivots are confirmed R bars after the pivot bar.
Orders generated at the close of bar t are filled at the open of bar t+1.
Prices in data are BID; ask = bid + spread.

Lines are handled in a "support" space so one routine serves both sides:
  ascending line on lows   -> y = low,   cc = close   (SELL setups when broken)
  descending line on highs -> y = -high, cc = -close  (BUY setups when broken)
"""
import numpy as np
from numba import njit

# exit reasons
EX_SL, EX_SAFETY, EX_TP, EX_END, EX_BE = 1, 2, 3, 4, 5


@njit(cache=True)
def atr_wilder(h, l, c, n):
    m = len(c)
    tr = np.empty(m)
    tr[0] = h[0] - l[0]
    for i in range(1, m):
        tr[i] = max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1]))
    a = np.empty(m)
    a[:] = np.nan
    if m <= n:
        return a
    s = 0.0
    for i in range(n):
        s += tr[i]
    a[n - 1] = s / n
    for i in range(n, m):
        a[i] = (a[i - 1] * (n - 1) + tr[i]) / n
    for i in range(n - 1):
        a[i] = a[n - 1]
    return a


@njit(cache=True)
def find_pivots(y, L, R):
    """Pivot lows of y (use y=low for swing lows, y=-high for swing highs). Returns pivot indices."""
    n = len(y)
    out = np.empty(n, np.int64)
    k = 0
    for i in range(L, n - R):
        v = y[i]
        ok = True
        for j in range(i - L, i):
            if y[j] < v:
                ok = False
                break
        if ok:
            for j in range(i + 1, i + R + 1):
                if y[j] <= v:
                    ok = False
                    break
        if ok:
            out[k] = i
            k += 1
    return out[:k]


@njit(cache=True)
def best_line(y, cc, atr, piv, npiv, K, t, tol, min_touch, min_span):
    """Search pairs (A,B) among the last K confirmed pivots. A valid line:
       - slope > 0 in y-space (ascending support)
       - no bar from A..t pokes through by more than tol*ATR (wick validation)
       - no close beyond the line after B (not already broken)
       - >= min_touch pivot touches within tol*ATR
    Preference: most recent last touch, then most touches, then steepest
    (steepest = 'previous B becomes new A' progression)."""
    best_ok = False
    b_ia = -1
    b_slope = 0.0
    b_touch = 0
    b_last = -1
    lo = npiv - K
    if lo < 0:
        lo = 0
    for ai in range(lo, npiv - 1):
        ia = piv[ai]
        ya = y[ia]
        for bi in range(ai + 1, npiv):
            ib = piv[bi]
            if ib - ia < min_span:
                continue
            slope = (y[ib] - ya) / (ib - ia)
            if slope <= 0.0:
                continue
            ok = True
            for j in range(ia, t + 1):
                ln = ya + slope * (j - ia)
                if y[j] < ln - tol * atr[j]:
                    ok = False
                    break
                if j > ib and cc[j] < ln:
                    ok = False
                    break
            if not ok:
                continue
            touches = 0
            last = -1
            for pi in range(ai, npiv):
                p = piv[pi]
                ln = ya + slope * (p - ia)
                if abs(y[p] - ln) <= tol * atr[p]:
                    touches += 1
                    last = p
            if touches < min_touch:
                continue
            better = False
            if not best_ok:
                better = True
            elif last > b_last:
                better = True
            elif last == b_last and touches > b_touch:
                better = True
            elif last == b_last and touches == b_touch and slope > b_slope:
                better = True
            if better:
                best_ok = True
                b_ia = ia
                b_slope = slope
                b_touch = touches
                b_last = last
    return best_ok, b_ia, b_slope, b_touch, b_last


@njit(cache=True)
def safety_line(y, w0, s, min_gap):
    """Rising support in y-space drawn before entry: A = extreme (lowest y) in [w0, s];
    B = lower-hull point after A (min slope) so no candle between A and s pierces the line."""
    if w0 < 0:
        w0 = 0
    ia = w0
    for j in range(w0, s + 1):
        if y[j] < y[ia]:
            ia = j
    best = 1e18
    ib = -1
    for j in range(ia + min_gap, s + 1):
        sl = (y[j] - y[ia]) / (j - ia)
        if sl < best:
            best = sl
            ib = j
    if ib < 0 or best <= 0.0:
        return False, ia, 0.0, ib
    return True, ia, best, ib


@njit(cache=True)
def run(o, h, l, c, atr, conv, bias,
        piv_lo, piv_hi, R,
        mode, wait, tol, min_touch, K, min_span, brk_atr,
        sl_buf, min_sl_atr, max_sl_atr, safety_gap, safety_adjust, use_safety,
        tp_r, be_r, use_bias, need_confirm_candle,
        spread, slip, comm_rate, risk, equity0, start, end_, max_line_age,
        allow_long, allow_short, p1_r, p1_frac):
    n = len(c)
    # y-spaces
    yl = l
    yh = -h
    cl = c
    ch = -c

    max_tr = 20000
    tr_dir = np.zeros(max_tr, np.int64)
    tr_sig = np.zeros(max_tr, np.int64)
    tr_ent = np.zeros(max_tr, np.int64)
    tr_ex = np.zeros(max_tr, np.int64)
    tr_ep = np.zeros(max_tr)
    tr_xp = np.zeros(max_tr)
    tr_sl = np.zeros(max_tr)
    tr_units = np.zeros(max_tr)
    tr_pnl = np.zeros(max_tr)
    tr_risk = np.zeros(max_tr)
    tr_reason = np.zeros(max_tr, np.int64)
    tr_eq = np.zeros(max_tr)
    tr_lside = np.zeros(max_tr, np.int64)   # 0 asc-lows line, 1 desc-highs line
    tr_lia = np.zeros(max_tr, np.int64)
    tr_lsl = np.zeros(max_tr)
    tr_ly0 = np.zeros(max_tr)
    tr_llast = np.zeros(max_tr, np.int64)
    tr_brk = np.zeros(max_tr, np.int64)
    tr_p1bar = np.full(max_tr, -1, np.int64)
    tr_p1px = np.zeros(max_tr)
    ntr = 0
    pe_lside = 0
    pe_lia = 0
    pe_lsl = 0.0
    pe_ly0 = 0.0
    pe_llast = 0
    pe_brk = 0

    eq_curve = np.empty(n)
    eq_curve[:] = equity0
    brk_dir = np.zeros(n, np.int64)   # breakout events (for HTF bias / indicator parity)

    equity = equity0
    # pivot pointers
    nlo = 0
    nhi = 0
    # active lines: 0 = ascending on lows (sell on break), 1 = descending on highs (buy on break)
    ln_ok = np.zeros(2, np.bool_)
    ln_ia = np.zeros(2, np.int64)
    ln_sl = np.zeros(2)
    ln_y0 = np.zeros(2)
    ln_last = np.zeros(2, np.int64)
    # pending setups (mode B) per side
    st_ok = np.zeros(2, np.bool_)
    st_brk = np.zeros(2, np.int64)
    st_ia = np.zeros(2, np.int64)
    st_sl = np.zeros(2)
    st_y0 = np.zeros(2)
    st_last = np.zeros(2, np.int64)

    pos = 0
    p_units = 0.0
    p_entry = 0.0
    p_sl = 0.0
    p_tp = 0.0
    p_riskd = 0.0
    p_riskusd = 0.0
    p_sig = 0
    p_ent = 0
    p_eq_before = 0.0
    p_be_done = False
    p_p1 = 0.0
    p_p1_done = False
    # safety line in y-space of the trade
    sf_ok = False
    sf_ia = 0
    sf_y0 = 0.0
    sf_slope = 0.0
    sf_ib = 0
    pend_exit = False
    pend_entry = 0
    pe_sl = 0.0
    pe_sig = 0
    pe_sf_ok = False
    pe_sf_ia = 0
    pe_sf_y0 = 0.0
    pe_sf_slope = 0.0
    pe_sf_ib = 0

    for t in range(start, end_):
        # ---------- execution at open of t ----------
        if pos != 0 and pend_exit:
            if pos == 1:
                xp = o[t] - slip
            else:
                xp = o[t] + spread + slip
            pnl = pos * (xp - p_entry) * p_units * conv[t] - comm_rate * p_units * xp * conv[t]
            equity += pnl
            tr_xp[ntr] = xp
            tr_ex[ntr] = t
            tr_pnl[ntr] = equity - p_eq_before
            tr_reason[ntr] = EX_SAFETY
            tr_eq[ntr] = equity
            ntr += 1
            pos = 0
            pend_exit = False
        if pos == 0 and pend_entry != 0 and ntr < max_tr - 1:
            d = pend_entry
            if d == 1:
                ep = o[t] + spread + slip
                dist = ep - pe_sl
            else:
                ep = o[t] - slip
                dist = pe_sl - ep
            cv = conv[t - 1]
            if dist > 0 and cv > 0:
                units = equity * risk / (dist * cv)
                p_eq_before = equity
                equity -= comm_rate * units * ep * cv
                pos = d
                p_units = units
                p_entry = ep
                p_sl = pe_sl
                p_riskd = dist
                p_riskusd = p_eq_before * risk
                p_tp = ep + d * tp_r * dist if tp_r > 0 else 0.0
                p_sig = pe_sig
                p_ent = t
                p_be_done = False
                p_p1 = ep + d * p1_r * dist if p1_r > 0 else 0.0
                p_p1_done = False
                sf_ok = pe_sf_ok
                sf_ia = pe_sf_ia
                sf_y0 = pe_sf_y0
                sf_slope = pe_sf_slope
                sf_ib = pe_sf_ib
                tr_dir[ntr] = d
                tr_sig[ntr] = pe_sig
                tr_ent[ntr] = t
                tr_ep[ntr] = ep
                tr_sl[ntr] = pe_sl
                tr_units[ntr] = units
                tr_risk[ntr] = p_riskusd
                tr_lside[ntr] = pe_lside
                tr_lia[ntr] = pe_lia
                tr_lsl[ntr] = pe_lsl
                tr_ly0[ntr] = pe_ly0
                tr_llast[ntr] = pe_llast
                tr_brk[ntr] = pe_brk
                tr_p1bar[ntr] = -1
        pend_entry = 0

        # ---------- intrabar stop / target ----------
        if pos != 0:
            hit = False
            xp = 0.0
            reason = 0
            if pos == 1:
                if l[t] <= p_sl:
                    hit = True
                    xp = min(o[t], p_sl) - slip
                    reason = EX_BE if p_be_done else EX_SL
                elif p_tp > 0 and h[t] >= p_tp:
                    hit = True
                    xp = max(o[t], p_tp) if o[t] > p_tp else p_tp
                    reason = EX_TP
            else:
                if h[t] + spread >= p_sl:
                    hit = True
                    xp = max(o[t] + spread, p_sl) + slip
                    reason = EX_BE if p_be_done else EX_SL
                elif p_tp > 0 and l[t] + spread <= p_tp:
                    hit = True
                    xp = min(o[t] + spread, p_tp) if o[t] + spread < p_tp else p_tp
                    reason = EX_TP
            # scale-out (checked only if the stop was not hit in this bar: conservative ordering)
            if ((not hit) or reason == EX_TP) and p1_r > 0 and not p_p1_done:
                if (pos == 1 and h[t] >= p_p1) or (pos == -1 and l[t] + spread <= p_p1):
                    q = p_units * p1_frac
                    pnl = pos * (p_p1 - p_entry) * q * conv[t] - comm_rate * q * p_p1 * conv[t]
                    equity += pnl
                    p_units -= q
                    p_p1_done = True
                    tr_p1bar[ntr] = t
                    tr_p1px[ntr] = p_p1
                    p_sl = p_entry  # stop to breakeven on the remainder
                    p_be_done = True
                    if p_units <= 1e-12:
                        hit = True
                        xp = p_p1
                        reason = EX_TP
            if hit:
                pnl = pos * (xp - p_entry) * p_units * conv[t] - comm_rate * p_units * xp * conv[t]
                if p_units <= 1e-12:
                    pnl = 0.0
                equity += pnl
                tr_xp[ntr] = xp
                tr_ex[ntr] = t
                tr_pnl[ntr] = equity - p_eq_before
                tr_reason[ntr] = reason
                tr_eq[ntr] = equity
                ntr += 1
                pos = 0

        # ---------- close-of-bar management ----------
        if pos != 0:
            # safety line exit (close confirmation) -> next open
            if use_safety and sf_ok:
                yv = sf_y0 + sf_slope * (t - sf_ia)
                ccv = c[t] if pos == 1 else -c[t]
                if ccv < yv:
                    pend_exit = True
            # breakeven
            if be_r > 0 and not p_be_done:
                if pos == 1 and h[t] - p_entry >= be_r * p_riskd:
                    p_sl = max(p_sl, p_entry)
                    p_be_done = True
                elif pos == -1 and p_entry - (l[t] + spread) >= be_r * p_riskd:
                    p_sl = min(p_sl, p_entry)
                    p_be_done = True

        # ---------- pivots confirmed at t ----------
        new_lo = False
        new_hi = False
        while nlo < len(piv_lo) and piv_lo[nlo] + R <= t:
            nlo += 1
            new_lo = True
        while nhi < len(piv_hi) and piv_hi[nhi] + R <= t:
            nhi += 1
            new_hi = True

        # safety-line adjustment (variant): previous B -> new A, steeper line, only past data
        if pos != 0 and sf_ok and safety_adjust:
            if (pos == 1 and new_lo) or (pos == -1 and new_hi):
                if pos == 1:
                    p = piv_lo[nlo - 1]
                    yy = l
                else:
                    p = piv_hi[nhi - 1]
                    yy = -h
                if p > sf_ib + safety_gap - 1:
                    ns = (yy[p] - yy[sf_ib]) / (p - sf_ib)
                    if ns > sf_slope:
                        # validate: no bar between B and t below new line
                        okk = True
                        for j in range(sf_ib, t + 1):
                            if yy[j] < yy[sf_ib] + ns * (j - sf_ib) - 1e-12:
                                okk = False
                                break
                        if okk:
                            sf_ia = sf_ib
                            sf_y0 = yy[sf_ib]
                            sf_slope = ns
                            sf_ib = p

        if new_lo:
            ok, ia, slp, tch, last = best_line(yl, cl, atr, piv_lo, nlo, K, t, tol, min_touch, min_span)
            ln_ok[0] = ok
            ln_ia[0] = ia
            ln_sl[0] = slp
            ln_y0[0] = yl[ia] if ok else 0.0
            ln_last[0] = last
        if new_hi:
            ok, ia, slp, tch, last = best_line(yh, ch, atr, piv_hi, nhi, K, t, tol, min_touch, min_span)
            ln_ok[1] = ok
            ln_ia[1] = ia
            ln_sl[1] = slp
            ln_y0[1] = yh[ia] if ok else 0.0
            ln_last[1] = last

        # ---------- breakout detection (close beyond line) ----------
        for side in range(2):
            if not ln_ok[side]:
                continue
            if t - ln_last[side] > max_line_age:
                ln_ok[side] = False
                continue
            yv = ln_y0[side] + ln_sl[side] * (t - ln_ia[side])
            ccv = c[t] if side == 0 else -c[t]
            if ccv < yv - brk_atr * atr[t]:
                d = -1 if side == 0 else 1
                brk_dir[t] = d
                ln_ok[side] = False
                st_ok[side] = True
                st_brk[side] = t
                st_ia[side] = ln_ia[side]
                st_sl[side] = ln_sl[side]
                st_y0[side] = ln_y0[side]
                st_last[side] = ln_last[side]

        # ---------- entry signal ----------
        if pos == 0 and not pend_exit:
            for side in range(2):
                if not st_ok[side]:
                    continue
                d = -1 if side == 0 else 1
                s = -1
                if mode == 0:
                    if st_brk[side] == t:
                        s = t
                    st_ok[side] = False if st_brk[side] < t else st_ok[side]
                else:
                    if t > st_brk[side]:
                        if t - st_brk[side] > wait:
                            st_ok[side] = False
                            continue
                        yv = st_y0[side] + st_sl[side] * (t - st_ia[side])
                        # back in line space: side0 line = yv (price), side1 line = -yv
                        if side == 0:
                            linev = yv
                            # failed breakout: close back above broken ascending line
                            if c[t] > linev:
                                st_ok[side] = False
                                continue
                            touch = h[t] >= linev - tol * atr[t]
                            confirm = (c[t] < o[t]) or (not need_confirm_candle)
                            if touch and confirm and c[t] < linev:
                                s = t
                        else:
                            linev = -yv
                            if c[t] < linev:
                                st_ok[side] = False
                                continue
                            touch = l[t] <= linev + tol * atr[t]
                            confirm = (c[t] > o[t]) or (not need_confirm_candle)
                            if touch and confirm and c[t] > linev:
                                s = t
                if s < 0:
                    continue
                st_ok[side] = False
                if use_bias and bias[t] != d:
                    continue
                if d == 1 and not allow_long[t]:
                    continue
                if d == -1 and not allow_short[t]:
                    continue
                # ---- initial stop: most recent confirmed swing beyond price ----
                slv = 0.0
                found = False
                if d == 1:
                    for k in range(nlo - 1, -1, -1):
                        p = piv_lo[k]
                        if l[p] < c[s]:
                            slv = l[p] - sl_buf * atr[s]
                            found = True
                            break
                    if found and c[s] - slv < min_sl_atr * atr[s]:
                        slv = c[s] - min_sl_atr * atr[s]
                    if found and c[s] - slv > max_sl_atr * atr[s]:
                        found = False
                else:
                    for k in range(nhi - 1, -1, -1):
                        p = piv_hi[k]
                        if h[p] > c[s]:
                            slv = h[p] + spread + sl_buf * atr[s]
                            found = True
                            break
                    if found and slv - c[s] < min_sl_atr * atr[s]:
                        slv = c[s] + min_sl_atr * atr[s]
                    if found and slv - c[s] > max_sl_atr * atr[s]:
                        found = False
                if not found:
                    continue
                # ---- safety line drawn before entry ----
                yy = l if d == 1 else -h
                sok, sia, sslope, sib = safety_line(yy, st_last[side], s, safety_gap)
                if use_safety and not sok:
                    continue
                pend_entry = d
                pe_sl = slv
                pe_sig = s
                pe_sf_ok = sok
                pe_sf_ia = sia
                pe_sf_y0 = yy[sia]
                pe_sf_slope = sslope
                pe_sf_ib = sib
                pe_lside = side
                pe_lia = st_ia[side]
                pe_lsl = st_sl[side]
                pe_ly0 = st_y0[side]
                pe_llast = st_last[side]
                pe_brk = st_brk[side]
                break

        # ---------- mark to market ----------
        if pos != 0:
            px = c[t] if pos == 1 else c[t] + spread
            eq_curve[t] = equity + pos * (px - p_entry) * p_units * conv[t]
        else:
            eq_curve[t] = equity

    # close any open trade at end
    if pos != 0:
        t = end_ - 1
        xp = c[t] if pos == 1 else c[t] + spread
        pnl = pos * (xp - p_entry) * p_units * conv[t] - comm_rate * p_units * xp * conv[t]
        equity += pnl
        tr_xp[ntr] = xp
        tr_ex[ntr] = t
        tr_pnl[ntr] = equity - p_eq_before
        tr_reason[ntr] = EX_END
        tr_eq[ntr] = equity
        ntr += 1
        eq_curve[t] = equity
    for t in range(end_, n):
        eq_curve[t] = equity

    return (tr_dir[:ntr], tr_sig[:ntr], tr_ent[:ntr], tr_ex[:ntr], tr_ep[:ntr], tr_xp[:ntr],
            tr_sl[:ntr], tr_units[:ntr], tr_pnl[:ntr], tr_risk[:ntr], tr_reason[:ntr], tr_eq[:ntr],
            eq_curve, brk_dir,
            tr_lside[:ntr], tr_lia[:ntr], tr_lsl[:ntr], tr_ly0[:ntr], tr_llast[:ntr], tr_brk[:ntr],
            tr_p1bar[:ntr], tr_p1px[:ntr])
