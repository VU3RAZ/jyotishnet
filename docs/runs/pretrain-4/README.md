# pretrain-4: the Sun frame for graha nodes (design v2.3, M5)

**Result: giving each graha its angle from the Sun cuts wrong yoga decisions on the
held-out set from 2,976 to 1,645 (45% fewer).** Whole-chart accuracy rises from
99.43% to 99.68%, the best of the four runs, at the same speed. Same data, model size,
oversampling and schedule as pretrain-3. The only change is the input: each graha node
also carries sin and cos of k × (its elongation from the Sun in the same varga), for
k = 1, 2 (design v2.3; `cont` 16 → 20 wide).

| | |
|---|---|
| Dates | 2 Dec 2026, 18:48 to about 21:45 IST (2.94 h) |
| Machine | GB10 (DellPromax), `torch.compile`, bf16 autocast, about 960 charts/s (as pretrain-3) |
| Code | commit `f5f203e` (engine 1.1.0): 13 vargas × 25 nodes × 9 edge types, Sun elongation on graha nodes |
| Model | `PretrainModel`, 7.04M parameters (1,024 more than pretrain-3: the wider input projection) |
| Data and training | as pretrain-3: 10M training charts, `--oversample 20000 --oversample-cap 50`, 19,835 steps of 512, scored on the 500k held-out set and the rare-yoga test set |
| Files here | `config.json`, `eval.json`, `eval-rare-test.json`, `evals.jsonl` |

The checkpoint is on the GB10 at `~/code/jyotishnet/runs/pretrain-4/checkpoint.pt`. It
does not load into the pretrain-3 model (the input is wider), nor the reverse.

## Held-out set (500,000 charts)

| Measure | pretrain-2 (37 nodes) | pretrain-3 (25 nodes) | pretrain-4 (25 + Sun frame) | Gate |
|---|---|---|---|---|
| Yogas, each decision | 99.991% | 99.989% | 99.994% | ≥ 99.5%, passed |
| Hidden-varga placement | 99.843% | 99.838% | 99.838% | ≥ 99.5%, passed |
| All 56 yoga decisions right in a whole chart | 99.53% | 99.43% | 99.68% | not gated |
| Wrong yoga decisions at logit 0 | 2,452 | 2,976 | 1,645 | |
| The same, each rule's threshold fitted | 2,284 | 2,228 | 1,519 | |
| Raja yoga, kendra-trikona lords (432,005 charts) | 99.92% recall | 99.79% | 99.96% | |
| Shubha Kartari on the Lagna (20,590) | 98.10% | 98.05% | 98.59% | |
| Papa Kartari on the Lagna (62,203) | 99.47% | 99.51% | 99.71% | |
| Shadbala, mean absolute error | 0.152 rupas | 0.149 | 0.147 | |

Errors per rule at logit 0, pretrain-3 → pretrain-4: Shubha Kartari 1,088 → 803, Papa
Kartari 856 → 497, Raja yoga 916 → 222, Dhana (wealth and trikona lords) 52 → 26.
Raja yoga's logits are also better centred this time (fitted threshold −1.00, against
−1.75). Its gain is unexpected, since the Sun angle plays no part in that rule; with
one run per configuration part of it may be run-to-run variation.

## Rare-yoga test set (126,953 charts)

| Measure | pretrain-2 | pretrain-3 | pretrain-4 |
|---|---|---|---|
| All 56 rules, every decision | 99.997% | 99.994% | 99.996% |
| Wrong yoga decisions | 212 | 420 | 307 |
| All 56 decisions right in a whole chart | 99.83% | 99.67% | 99.76% |
| The 13 rare Nabhasa yogas, recall | 100% (Mala 99.64%) | 100% (Mala 99.94%) | 100% (Mala 99.84%) |
| Shubha Kartari on the Lagna (696 charts) | 100% | 94.83% | 100% |
| Papa Kartari on the Lagna (9,220) | 99.92% | 99.40% | 99.80% |

## Kartari errors by the Moon's distance from the benefic line

Same table as in `docs/runs/pretrain-3/`: charts with the Moon in the 2nd or 12th from
the Lagna, by how far the Sun-Moon arc is from 90° (the engine's benefic line), with
the share where either Kartari rule is wrong.

| Distance from 90° | Charts | pretrain-2 | pretrain-3 | pretrain-4 |
|---|---|---|---|---|
| under 0.5° | 495 | 22.4% | 20.0% | 20.2% |
| 0.5 to 1° | 479 | 24.0% | 23.4% | 19.8% |
| 1 to 2° | 951 | 20.9% | 21.1% | 17.9% |
| 2 to 4° | 1,957 | 16.0% | 16.3% | 14.2% |
| 4 to 8° | 3,837 | 10.8% | 12.3% | 8.5% |
| 8 to 16° | 7,551 | 4.0% | 5.6% | 2.1% |
| over 16° | 68,098 | 0.21% | 0.26% | 0.11% |

The Sun frame helps most away from the line: errors more than 8° out fall by 60%
(602 → 234 charts). Within 2° of the line, about one chart in five is still wrong, close
to what the earlier runs got. So the model now reads the angle to about ±4°, not
±10°, but the step at exactly 90° is still not sharp. The errors still have the same
form: 93 to 100% of the wrong Kartari charts have the Moon in the 2nd or 12th, and the
misses have the Moon on the wrong side of the line.

## Learning curve (20,480 held-out charts per point)

| Step | Hours p-3 / p-4 | Yogas p-3 / p-4 | Placement p-3 / p-4 | Whole chart p-3 / p-4 |
|---|---|---|---|---|
| 2,000 | 0.30 / 0.30 | 94.311 / 94.864% | 99.062 / 98.874% | 2.6 / 4.4% |
| 4,000 | 0.59 / 0.59 | 98.022 / 98.090% | 99.655 / 99.646% | 30.8 / 31.7% |
| 8,000 | 1.19 / 1.18 | 99.783 / 99.831% | 99.780 / 99.764% | 88.6 / 91.1% |
| 12,000 | 1.78 / 1.77 | 99.964 / 99.970% | 99.816 / 99.806% | 98.1 / 98.4% |
| 16,000 | 2.37 / 2.37 | 99.985 / 99.990% | 99.826 / 99.824% | 99.2 / 99.5% |
| 19,835 | 2.95 / 2.94 | 99.990 / 99.994% | 99.834 / 99.833% | 99.5 / 99.7% |

pretrain-4 is ahead on yogas from the first point and as fast per step.

## Reading this

Each configuration was run once. The Sun frame is the clearest gain of the four runs:
fewer than half the wrong Kartari decisions away from the 90° line, and the best
whole-chart accuracy at the 25-node graph's cost. What is left is mostly charts with the
Moon within a few degrees of 90° from the Sun. A model that sees the angle should be
able to learn that threshold. Possible reasons it hasn't yet: these charts are rare (about
0.8% of charts are within 4° with the Moon in the 2nd or 12th), the threshold is a step
in a smooth input, and bf16 rounding of the input projection. Oversampling near-line
charts or a longer run would test the first; no change is proposed yet.
