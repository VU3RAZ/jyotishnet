# pretrain-6: stage 2, the temporal encoder (M5)

**Result: the model learns the running dashas (pratyantar 99.6%) and the transit facts
(good house, vedha, tara, Saturn's phase: all 100%) from dated queries. Kakshya reaches
90.4%, the one weak task. No stage-1 score fell; all of them improved on pretrain-5
(whole-chart 99.75% → 99.96%), so the design's 2% rollback rule is not triggered.**

First stage-2 run (design: Training curriculum, stage 2; DECISIONS row "Temporal encoder
and stage-2 pretraining"). Starts from pretrain-5's checkpoint and keeps the stage-1 tasks
and data (including `--moon-line`), adding two dated queries per chart (one drawn per
chart a step), the age uniform over 0-100 dasha years.

| | |
|---|---|
| Dates | 3 Dec 2026, 08:56 to 12:50 IST (3.87 h) |
| Machine | GB10 (DellPromax), `torch.compile`, bf16 autocast (time2vec in float32), ~780 charts/s |
| Code | commits `f4d056b`, `a814517` (engine 1.1.0) |
| Model | `StageTwoModel`, 11.80M parameters (7.04M stage-1 + temporal encoder and heads); init from `runs/pretrain-5/checkpoint.pt` (154 of 283 tensors, none skipped) |
| Data and training | as pretrain-5, plus `--train-temporal data/synth/train-temporal` (10M charts × 2 dates) and `--heldout-temporal`; 21,012 steps of 512, lr 3e-4 |
| Files here | `config.json`, `eval.json`, `eval-rare-test.json`, `evals.jsonl` |

The checkpoint is on the GB10 at `~/code/jyotishnet/runs/pretrain-6/checkpoint.pt`.

## Temporal tasks (500,000 held-out charts, one date each)

| Task | Accuracy |
|---|---|
| Running mahadasha / antardasha lord | 99.999% / 99.989% |
| Running pratyantardasha lord (not a token; inferred within the antardasha) | 99.62% |
| Masked dasha lords (15% of tokens hidden) | 99.9993% |
| Transit in a good house from the Moon | 100% |
| Vedha (that good house obstructed) | 99.99996% |
| Tara of each transiting graha | 100% |
| Saturn's phase (none, sade sati rising / peak / setting, kantaka, ashtama) | 100% |
| Kakshya lord gave a bindu (7 grahas) | **90.42%** |
| Every temporal answer right for a date | 49.1% |

Kakshya is the only task not solved. To answer it the model must find the transit's
3°45' kakshya, its lord, and whether that lord gave a bindu to the transit sign in the
natal Ashtakavarga, a lookup into an 8 × 12 table per graha. It was still climbing at the
end (89.0% at step 16,000, 90.4% at the end). Its errors are nearly all of the misses in
"every answer right for a date". If it matters downstream, the direct fix is to give each
transit token its kakshya lord's bindu table row as an input, as the design already does
for the transit Ashtakavarga scores.

## Stage-1 tasks: the rollback check

| Measure (held-out, 500k) | pretrain-5 | pretrain-6 |
|---|---|---|
| Yogas, each decision | 99.995% | 99.9992% |
| Wrong yoga decisions at logit 0 | 1,299 | 215 |
| All 56 yoga decisions right in a whole chart | 99.75% | 99.96% |
| Hidden-varga placement | 99.842% | 99.876% |
| Shubha / Papa Kartari on the Lagna recall | 99.32 / 99.85% | 99.79 / 99.94% |
| Shadbala, mean absolute error | 0.146 rupas | 0.145 |

| Measure (rare-yoga test, 126,953) | pretrain-5 | pretrain-6 |
|---|---|---|
| Wrong yoga decisions at logit 0 | 329 | 15 |
| All 56 decisions right in a whole chart | 99.75% | 99.99% |
| Mala recall (19,042 charts) | 99.71% | 99.95% |

Every stage-1 score improved. This is not evidence that the temporal tasks help the natal
ones: the stage-1 part simply got a second epoch (another 3.9 h of training on the same
data, the learning rate restarted from full). Early in the run the scores dipped as the
learning rate came back up (whole-chart 97.8% at step 2,000) and recovered by step
12,000. The point of the check is that stage 2 cost nothing.

## Learning curve (20,480 held-out charts per point)

| Step | Hours | Yogas | Whole chart | Placement | Pratyantar | Kakshya | Date exact |
|---|---|---|---|---|---|---|---|
| 2,000 | 0.37 | 99.959% | 97.8% | 99.808% | 91.6% | 66.4% | 4.8% |
| 4,000 | 0.74 | 99.960% | 97.9% | 99.817% | 96.3% | 72.4% | 10.0% |
| 8,000 | 1.47 | 99.982% | 99.1% | 99.820% | 98.3% | 78.3% | 17.4% |
| 12,000 | 2.21 | 99.992% | 99.6% | 99.840% | 98.8% | 84.8% | 31.2% |
| 16,000 | 2.94 | 99.998% | 99.9% | 99.851% | 99.4% | 89.0% | 43.8% |
| end | 3.87 | 99.999% | 99.97% | 99.881% | 99.6% | 90.4% | 48.9% |

## Reading this

One run, default school config only. The temporal encoder learns dashas and transit
rules from labelled dates and fusion with the natal nodes does not disturb the natal
encoder. What stage 2 has not shown: anything about real events (that is stage 3), and
whether kakshya would reach the others with more training or needs the bindu row as
input.
