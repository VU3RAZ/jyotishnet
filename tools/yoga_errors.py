# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Rahul Sathe
"""Profile the charts where a checkpoint gets a yoga wrong (Kartari, Raja yoga).

    python tools/yoga_errors.py DATA LOGITS.npz [LOGITS2.npz ...]

LOGITS come from tools/dump_yoga_logits.py on DATA. For each rule, compares the share
of each chart condition among all charts with the rule (or without it, for false
positives) and among the charts the model gets wrong.
"""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

import numpy as np

from jyotishnet_engine.shadbala import ShadbalaOptions, mercury_is_malefic
from jyotishnet_engine.yogas import Context, kartari, lords_related, _relations
from jyotishnet_model import synth

G9 = synth.POINTS[:9]                                  # Su .. Ke
LA = synth.POINTS.index("La")


def context(rec) -> tuple[Context, float]:
    lon = rec["lon"]
    signs = {g: int(lon[i] // 30) % 12 for i, g in enumerate(G9)}
    degs = {g: float(lon[i]) for i, g in enumerate(G9)}
    arc = abs((degs["Mo"] - degs["Su"] + 180) % 360 - 180)
    moon_b = arc >= 90.0
    merc_b = not mercury_is_malefic(signs, moon_b, ShadbalaOptions(mercury_rule="any"))
    return Context(int(lon[LA] // 30) % 12, signs, degs, moon_b, merc_b), arc


def kartari_features(ctx: Context, arc: float, by: str) -> list[str]:
    f = []
    h = {g: ctx.house(g) for g in G9}
    in2 = [g for g in G9 if h[g] == 2]
    in12 = [g for g in G9 if h[g] == 12]
    grp = ctx.benefics if by == "benefics" else ctx.malefics
    f.append(f"benefics in 2nd/12th: {sum(g in grp for g in in2)}/{sum(g in grp for g in in12)}"
             if by == "benefics" else
             f"malefics in 2nd/12th: {sum(g in grp for g in in2)}/{sum(g in grp for g in in12)}")
    if abs(arc - 90) < 6:
        f.append("Moon within 6 deg of the 90 deg benefic line")
    if "Mo" in in2 + in12:
        f.append("Moon in 2nd or 12th")
        f.append(f"Moon in 2nd/12th and {'benefic' if ctx.moon_benefic else 'malefic'}")
    if "Me" in in2 + in12:
        f.append("Mercury in 2nd or 12th")
        f.append(f"Mercury in 2nd/12th and {'benefic' if ctx.mercury_benefic else 'malefic'}")
        mates = [g for g in G9 if g != "Me" and ctx.signs[g] == ctx.signs["Me"]]
        if mates:
            f.append("Mercury in 2nd/12th with company")
    for g in ("Ra", "Ke"):
        if g in in2 + in12:
            f.append("a node in 2nd or 12th")
            break
    return f


def raja_features(ctx: Context) -> list[str]:
    f = []
    kinds = Counter()
    pairs = 0
    for ha in (1, 4, 7, 10):
        for hb in (1, 5, 9):
            if ha == hb:
                continue
            x, y = ctx.lord(ha), ctx.lord(hb)
            if x == y:
                continue
            rel = [r for r in _relations(ctx, x, y) if r in ("conjunction", "mutual_aspect", "exchange")]
            if rel:
                pairs += 1
                kinds.update(rel)
    f.append(f"related pairs: {min(pairs, 3)}{'+' if pairs >= 3 else ''}")
    for k in kinds:
        f.append(f"via {k}")
    if pairs == 1:
        f.append(f"single pair, via {'+'.join(sorted(kinds))}")
    special = {"Ma", "Ju", "Sa"}
    # mutual aspect that needs a special aspect (not just the 7th)
    for ha in (1, 4, 7, 10):
        for hb in (1, 5, 9):
            x, y = ctx.lord(ha), ctx.lord(hb)
            if x != y and "mutual_aspect" in _relations(ctx, x, y):
                d = (ctx.signs[y] - ctx.signs[x]) % 12 + 1
                if d != 7 and (x in special or y in special):
                    f.append("mutual aspect via a special aspect")
                    break
    return sorted(set(f))


def profile(name: str, recs, idx_all, wrong, feat) -> None:
    n_all, n_wrong = len(idx_all), len(wrong)
    if not n_wrong:
        print(f"  {name}: no errors")
        return
    ca, cw = Counter(), Counter()
    sample = idx_all if n_all <= 40000 else np.random.default_rng(0).choice(idx_all, 40000, replace=False)
    for i in sample:
        ca.update(feat(recs[i]))
    for i in wrong:
        cw.update(feat(recs[i]))
    print(f"  {name}: {n_wrong} wrong of {n_all}  (share among wrong vs among all; lift)")
    for k, v in sorted(cw.items(), key=lambda kv: -kv[1] / n_wrong)[:14]:
        a = ca[k] / len(sample)
        w = v / n_wrong
        print(f"    {w:6.1%} vs {a:6.1%}  x{(w / a) if a else float('inf'):5.1f}  {k}")


def moon_arc_table(recs, pred, tgt, rid) -> None:
    """Kartari error rate by the Moon's distance from the 90 deg benefic line (Moon in 2nd/12th)."""
    lon = recs["lon"]
    d = np.abs(np.abs((lon[:, 1] - lon[:, 0] + 180) % 360 - 180) - 90)
    la = (lon[:, LA] // 30).astype(int)
    mh = ((lon[:, 1] // 30).astype(int) - la) % 12 + 1
    near = (mh == 2) | (mh == 12)
    wrong = pred != tgt
    k = wrong[:, rid["shubha_kartari_lagna"]] | wrong[:, rid["papa_kartari_lagna"]]
    print(" Kartari errors by |Sun-Moon arc - 90 deg|, Moon in the 2nd or 12th:")
    bins = (0, 0.5, 1, 2, 4, 8, 16, 91)
    for a, b in zip(bins, bins[1:]):
        sel = near & (d >= a) & (d < b)
        print(f"   {a:>4}-{b:<3} deg  {sel.sum():7d} charts  {k[sel].sum():5d} wrong  {k[sel].mean():7.3%}")


def threshold_table(logit, tgt) -> None:
    """Errors per rule at logit 0 and at the best threshold on these same charts."""
    ths = np.arange(-4, 4.01, 0.25)
    e0 = ((logit > 0) != tgt).sum(0)
    eb = np.array([[((logit[:, j] > t) != tgt[:, j]).sum() for t in ths] for j in range(tgt.shape[1])])
    print(f" errors at 0: {e0.sum()}; with each rule's best threshold: {eb.min(1).sum()}")
    for j in np.argsort(-e0)[:6]:
        print(f"   {synth.RULE_IDS[j]:24s} {e0[j]:5d} -> {eb[j].min():5d} at {ths[eb[j].argmin()]:+.2f}")


def main() -> None:
    data, files = Path(sys.argv[1]), sys.argv[2:]
    _, recs = synth.load(data)
    rid = {r: i for i, r in enumerate(synth.RULE_IDS)}
    cache: dict[int, tuple[Context, float]] = {}

    def ctx_of(rec):
        k = int(rec["index"])
        if k not in cache:
            cache[k] = context(rec)
        return cache[k]

    for f in files:
        z = np.load(f)
        pred, tgt = z["logit"] > 0, z["target"]
        print(f"== {f}")
        threshold_table(z["logit"], tgt)
        moon_arc_table(recs, pred, tgt, rid)
        for rule, by in (("shubha_kartari_lagna", "benefics"), ("papa_kartari_lagna", "malefics"),
                         ("raja_kendra_trikona", None)):
            j = rid[rule]
            pos, neg = np.flatnonzero(tgt[:, j]), np.flatnonzero(~tgt[:, j])
            fn = pos[~pred[pos, j]]
            fp = neg[pred[neg, j]]
            if by:
                def feat(rec, by=by):
                    c, arc = ctx_of(rec)
                    return kartari_features(c, arc, by)
            else:
                def feat(rec):
                    return raja_features(ctx_of(rec)[0])
            # Sanity: the rebuilt context reproduces the engine's label.
            for i in list(fn[:50]) + list(fp[:50]):
                c, _ = ctx_of(recs[i])
                ok = (kartari(c, {"of_point": "La", "by": by})[0] if by else
                      lords_related(c, {"houses_a": [1, 4, 7, 10], "houses_b": [1, 5, 9]})[0])
                assert ok == bool(tgt[i, j]), (rule, i)
            print(f" {rule}")
            profile("missed (false negative)", recs, pos, fn, feat)
            profile("false positive", recs, neg, fp, feat)


if __name__ == "__main__":
    main()
