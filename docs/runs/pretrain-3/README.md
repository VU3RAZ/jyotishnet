# pretrain-3: the 25-node chart graph (design v2.2, M5)

**Result: the 25-node graph trains 36% faster and passes the gate, but is slightly
weaker on a few yogas.** Same data, model size, oversampling and schedule as
pretrain-2. The only change is the chart graph: the 12 rashi nodes and the house-sign
edge are removed, leaving 25 nodes per varga graph (design v2.2). The run took 2.95 h
against 4.62 h. Most scores match pretrain-2. The clearest loss is Raja yoga from
kendra-trikona lords (recall 99.79% against 99.92%).

| | |
|---|---|
| Dates | 2 Dec 2026, about 14:00 to 17:05 IST (2.95 h) |
| Machine | GB10 (DellPromax), `torch.compile`, bf16 autocast, median 961 charts/s (pretrain-2: 613) |
| Code | commit `3af9a03` (engine 1.1.0): 13 vargas × 25 nodes × 9 edge types |
| Model | `PretrainModel`, 7.04M parameters (pretrain-2: 7.08M; the 12 rashi entity embeddings and one edge type are gone) |
| Data and training | as pretrain-2: 10M training charts, `--oversample 20000 --oversample-cap 50`, 19,835 steps of 512, scored on the 500k held-out set and the rare-yoga test set |
| Files here | `config.json`, `eval.json`, `eval-rare-test.json`, `evals.jsonl` |

The checkpoint is on the GB10 at `~/code/jyotishnet/runs/pretrain-3/checkpoint.pt`. It
does not load into the 37-node model, and the earlier checkpoints do not load into this one.

## Held-out set (500,000 charts)

| Measure | pretrain-2 (37 nodes) | pretrain-3 (25 nodes) | Gate |
|---|---|---|---|
| Yogas, each decision | 99.991% | 99.989% | ≥ 99.5%, passed |
| Hidden-varga placement | 99.843% | 99.838% | ≥ 99.5%, passed |
| All 56 yoga decisions right in a whole chart | 99.53% | 99.43% | not gated |
| Raja yoga, kendra-trikona lords (432,005 charts) | 99.92% recall | 99.79% recall | |
| Shubha Kartari on the Lagna (20,590) | 98.10% | 98.05% | |
| Papa Kartari on the Lagna (62,203) | 99.47% | 99.51% | |
| Hala, Mala (124, 323) | 100%, 100% | 100%, 100% | |
| Shadbala, mean absolute error | 0.152 rupas | 0.149 rupas | |

Most of the drop in whole-chart accuracy is Raja yoga from kendra-trikona lords: about
560 more of its 432,005 charts missed. That yoga depends on which graha lords which
house. The lordship edges (graha to bhava) are the same in both graphs, so the cause is
not a lost edge. A likely one is that the 12 rashi nodes also served as spare tokens
the attention could compute with. This is unconfirmed. A few rules got slightly better
(Vasumati, Adhi, Amala).

## Rare-yoga test set (126,953 charts)

| Measure | pretrain-1 | pretrain-2 | pretrain-3 |
|---|---|---|---|
| All 56 rules, every decision | 99.962% | 99.997% | 99.994% |
| All 56 decisions right in a whole chart | 98.07% | 99.83% | 99.67% |
| The 13 rare Nabhasa yogas, recall | 94.4% to 100% | 100% (Mala 99.64%) | 100% (Mala 99.94%) |
| Shubha Kartari on the Lagna (696 charts) | 100% | 100% | 94.83% |
| Papa Kartari on the Lagna (9,220) | 98.33% | 99.92% | 99.40% |

The rare yogas hold up without rashi nodes. The Kartari yogas on the Lagna are weaker
on these unusual charts (Shubha Kartari on only 696 charts, so 36 misses). Both depend
on the bhavas either side of the Lagna and were already the weakest common yogas, so
the next step is to inspect their failing charts.

## Learning curve (20,480 held-out charts per point)

| Step | pretrain-2 hours | pretrain-3 hours | Yogas p-2 / p-3 | Placement p-2 / p-3 | Whole chart p-2 / p-3 |
|---|---|---|---|---|---|
| 4,000 | 0.93 | 0.59 | 98.208 / 98.022% | 99.690 / 99.655% | 34.7 / 30.8% |
| 8,000 | 1.87 | 1.19 | 99.832 / 99.783% | 99.790 / 99.780% | 91.1 / 88.6% |
| 12,000 | 2.80 | 1.78 | 99.969 / 99.964% | 99.824 / 99.816% | 98.3 / 98.1% |
| 16,000 | 3.73 | 2.37 | 99.989 / 99.985% | 99.836 / 99.826% | 99.4 / 99.2% |
| 19,835 | 4.62 | 2.95 | 99.991 / 99.990% | 99.840 / 99.834% | 99.5 / 99.5% |

pretrain-3 learns a little more slowly per step and catches up by the end. By
wall-clock time it is ahead throughout. At 2.95 h it matches pretrain-2 at about 4 h.

## Reading this

Each configuration was run once, so differences of a few hundredths of a percent may
be run-to-run noise. The Raja-yoga gap (about 560 charts) is probably real. The 25-node
graph gives the same quality per hour of training with a third less compute per step.
To match the 37-node graph per step it needs a little more training: the 1.7 h saved
would buy about 0.6 of another epoch.
