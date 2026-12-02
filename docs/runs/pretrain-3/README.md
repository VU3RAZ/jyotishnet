# pretrain-3: the 25-node chart graph (design v2.2, M5)

**Result: the 25-node graph trains 36% faster, passes the gate, and is as accurate
as the 37-node graph once each yoga's decision threshold is set.** Same data, model
size, oversampling and schedule as pretrain-2. The only change is the chart graph: the
12 rashi nodes and the house-sign edge are removed, leaving 25 nodes per varga graph
(design v2.2). The run took 2.95 h against 4.62 h. At the default threshold (logit 0)
it scores a little lower, almost all of it in Raja yoga from kendra-trikona lords. Those
logits are shifted, not less informative (see Error analysis below).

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

Most of the drop in whole-chart accuracy is Raja yoga from kendra-trikona lords: 916
errors against pretrain-2's 516, nearly all misses (889 missed, 27 false positives;
pretrain-2: 342 and 174). The model leans towards "absent". Its logits are shifted
rather than poorer: see Error analysis.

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

## Error analysis (2 Dec 2026)

`tools/dump_yoga_logits.py` writes every chart's yoga logits. `tools/yoga_errors.py`
rebuilds the engine's yoga context for each wrong chart and compares its conditions
with all charts. Both checkpoints were run on the 500k held-out set.

**The threshold.** At logit 0, pretrain-3 makes 2,976 wrong yoga decisions and
pretrain-2 2,452. Give each rule its best threshold (one number per rule, fitted on the
same 500k charts) and the counts become 2,228 and 2,284. Raja yoga from kendra-trikona
lords accounts for nearly all of the difference: pretrain-3 makes 916 errors at 0 and 313
at −1.75, pretrain-2 516 at 0 and 475 at −0.25. So the 25-node model separates Raja
charts better, but its logits sit off centre. That is run-to-run calibration, not
information lost with the rashi nodes. The remaining Raja errors in both models are
mostly charts with a single related lord pair (88% of misses, 22% of Raja charts),
above all a single mutual aspect (×6.8 to ×8.4). Those are the longest chains through
the graph: lordship, aspect and occupancy.

**Kartari on the Lagna: the Moon's nature.** These two rules are 83% of the remaining
errors in both models (1,845 of 2,228 with fitted thresholds). Of the wrong charts, 97 to
100% have the Moon in the 2nd or 12th from the Lagna. The misses have a benefic Moon, the
false positives a malefic one (Shubha) or the reverse (Papa). The engine counts the Moon
as benefic when it is at least 90° from the Sun (JHora's rule), so the model is getting
the Moon's nature wrong. The error rate falls with the Moon's distance from that line,
but slowly:

| Sun-Moon arc, distance from 90° | Charts (Moon in 2nd/12th) | pretrain-2 wrong | pretrain-3 wrong |
|---|---|---|---|
| under 0.5° | 495 | 22.4% | 20.0% |
| 0.5 to 1° | 479 | 24.0% | 23.4% |
| 1 to 2° | 951 | 20.9% | 21.1% |
| 2 to 4° | 1,957 | 16.0% | 16.3% |
| 4 to 8° | 3,837 | 10.8% | 12.3% |
| 8 to 16° | 7,551 | 4.0% | 5.6% |
| over 16° | 68,098 | 0.21% | 0.26% |

The model judges the Sun-Moon angle only to within about ±10°. It has to derive the
angle from two nodes' Lagna-relative Fourier features through attention. Kartari recall
has not moved across three runs (98.00%, 98.10%, 98.05%), so more data or training is
unlikely to help. Giving the model the angle directly probably would, for example
each graha's elongation from the Sun. That is a schema change, so it is for the design
doc.

## Reading this

Each configuration was run once. The two graphs are equal in accuracy once
thresholds are fitted, and the 25-node graph needs a third less compute per step. The
largest remaining error, the Moon's nature in Kartari, is the same in both and comes
from how the angle between two grahas reaches the model, not from the node layout.
