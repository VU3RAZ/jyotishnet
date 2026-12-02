# pretrain-5: more close-call Moon charts (M5)

**Result: Kartari errors on the Lagna fall by 41% (1,300 → 769 on the held-out set), and
whole-chart accuracy reaches 99.75%, the best so far.** Same graph, model and data as
pretrain-4 (design v2.3). The only change: charts with the Moon in the 2nd or 12th from
the Lagna and the Sun-Moon arc within 8° of 90° (the engine's benefic line) are seen 5
times an epoch instead of once (`--moon-line 8 --moon-line-reps 4`, commit `277ed54`).
That is 150,632 training charts and 602,528 extra charts an epoch (+6%), so the run is
21,012 steps instead of 19,835.

The gain is all between 2° and 16° from the line. Within 2°, about one chart in six is
still wrong, about as before.

| | |
|---|---|
| Dates | 2 Dec 2026, 22:23 to 3 Dec about 01:30 IST (3.12 h) |
| Machine | GB10 (DellPromax), `torch.compile`, bf16 autocast, 960 charts/s |
| Code | commit `277ed54` (engine 1.1.0): 13 vargas × 25 nodes × 9 edge types, Sun frame |
| Model | `PretrainModel`, 7.04M parameters (as pretrain-4) |
| Data and training | 10M training charts, `--oversample 20000 --oversample-cap 50 --moon-line 8 --moon-line-reps 4`, 21,012 steps of 512 (10.76M charts an epoch), scored on the 500k held-out set and the rare-yoga test set |
| Files here | `config.json`, `eval.json`, `eval-rare-test.json`, `evals.jsonl` |

The checkpoint is on the GB10 at `~/code/jyotishnet/runs/pretrain-5/checkpoint.pt`. It has
the same shape as pretrain-4's.

## Held-out set (500,000 charts)

| Measure | pretrain-3 | pretrain-4 | pretrain-5 |
|---|---|---|---|
| Yogas, each decision | 99.989% | 99.994% | 99.995% |
| Hidden-varga placement | 99.838% | 99.838% | 99.842% |
| All 56 yoga decisions right in a whole chart | 99.43% | 99.68% | 99.75% |
| Wrong yoga decisions at logit 0 | 2,976 | 1,645 | 1,299 |
| The same, each rule's threshold fitted | 2,228 | 1,519 | 890 |
| Shubha Kartari on the Lagna, wrong decisions (recall) | 1,088 (98.05%) | 803 (98.59%) | 516 (99.32%) |
| Papa Kartari on the Lagna, wrong decisions (recall) | 856 (99.51%) | 497 (99.71%) | 253 (99.85%) |
| Raja yoga, kendra-trikona lords, wrong decisions (recall) | 916 (99.79%) | 222 (99.96%) | 425 (99.91%) |
| Mala recall (323 charts) | 100% | 100% | 99.69% (1 miss) |
| Shadbala, mean absolute error | 0.149 rupas | 0.147 | 0.146 |

Raja yoga's errors at logit 0 went back up (222 → 425), but with each rule's threshold
fitted they fell (154 → 119, at −1.75). As in pretrain-3, its logits sit off centre and
how far differs from run to run. It is calibration, not lost information.

## Kartari errors by the Moon's distance from the benefic line

Charts with the Moon in the 2nd or 12th from the Lagna, by how far the Sun-Moon arc is
from 90°, with the share where either Kartari rule is wrong (held-out set).

| Distance from 90° | Charts | pretrain-3 | pretrain-4 | pretrain-5 |
|---|---|---|---|---|
| under 0.5° | 495 | 20.0% | 20.2% | 18.4% |
| 0.5 to 1° | 479 | 23.4% | 19.8% | 18.4% |
| 1 to 2° | 951 | 21.1% | 17.9% | 16.5% |
| 2 to 4° | 1,957 | 16.3% | 14.2% | 8.1% |
| 4 to 8° | 3,837 | 12.3% | 8.5% | 2.6% |
| 8 to 16° | 7,551 | 5.6% | 2.1% | 0.33% |
| over 16° | 68,098 | 0.26% | 0.11% | 0.10% |

From 2° to 16° out, errors fell by 63% against pretrain-4 (763 → 283 charts). Within 2°,
they fell only from 365 to 336. The training charts within 2° were repeated as often as
the rest, so it is not for lack of examples: the model now reads the angle to about ±2°
but not finer. The few charts within 2° are now most of what is left (336 of 769 Kartari
errors).

## Rare-yoga test set (126,953 charts)

| Measure | pretrain-3 | pretrain-4 | pretrain-5 |
|---|---|---|---|
| All 56 rules, every decision | 99.994% | 99.996% | 99.995% |
| Wrong yoga decisions at logit 0 / thresholds fitted | 420 / – | 307 / 53 | 329 / 34 |
| All 56 decisions right in a whole chart | 99.67% | 99.76% | 99.75% |
| The 13 rare Nabhasa yogas, recall | 100% (Mala 99.94%) | 100% (Mala 99.84%) | 100% (Mala 99.71%) |
| Shubha / Papa Kartari on the Lagna recall | 94.83 / 99.40% | 100 / 99.80% | 100 / 99.90% |

Mala's recall drifts down a little from run to run (99.94, 99.84, 99.71% on 19,042
charts). It is still the one rare yoga below 100%, worth watching.

## Learning curve (20,480 held-out charts per point)

| Step | Hours p-4 / p-5 | Yogas p-4 / p-5 | Placement p-4 / p-5 | Whole chart p-4 / p-5 |
|---|---|---|---|---|
| 4,000 | 0.59 / 0.59 | 98.090 / 98.073% | 99.646 / 99.647% | 31.7 / 31.4% |
| 8,000 | 1.18 / 1.19 | 99.831 / 99.790% | 99.764 / 99.767% | 91.1 / 88.9% |
| 12,000 | 1.77 / 1.78 | 99.970 / 99.962% | 99.806 / 99.811% | 98.4 / 97.9% |
| 16,000 | 2.37 / 2.37 | 99.990 / 99.988% | 99.824 / 99.833% | 99.5 / 99.4% |
| end | 2.94 / 3.12 | 99.994 / 99.995% | 99.833 / 99.845% | 99.7 / 99.8% |

pretrain-5 trails slightly mid-run (its learning rate falls more slowly over the longer
run) and finishes ahead.

## Reading this

Each configuration was run once. Repeating close-call charts is cheap (+6% time) and
clearly helps from 2° out, so it should stay on for later runs. Within 2° of 90° (about
0.4% of charts), the model is still wrong on about one chart in six. In a real chart, 2°
of Sun-Moon arc is about 4 hours of birth time, so a rule this sensitive is decided by
the birth time more than by the model. Pushing further would need a different input
(for example the Moon's benefic flag itself, which would be giving the engine's answer
away) rather than more of the same training.
