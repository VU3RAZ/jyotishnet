# pretrain-2: oversampling charts with rare yogas (M5)

**Result: oversampling fixed the rare yogas at no cost elsewhere.** On a test set of
126,953 charts that each hold at least one rare Nabhasa yoga, every rare yoga's recall is
100% except Mala (99.64%). pretrain-1, scored on the same set, misses up to 5.6% of
some of them. On the ordinary held-out set the two runs score the same, and the phase 2
gate passes again.

| | |
|---|---|
| Dates | 2 Dec 2026, about 09:10 to 13:50 IST (4.62 h) |
| Machine | GB10 (DellPromax), `torch.compile`, bf16 autocast, about 613 charts/s |
| Code | commit `ebd6706` (engine 1.1.0); 37-node chart graph, as in pretrain-1 |
| Model | same as pretrain-1: `PretrainModel`, 7.08M parameters, raw branch only |
| Data | as pretrain-1 (10M training charts, seed 1; 500k held-out, seed 2), plus the rare-yoga test set below |
| Training | as pretrain-1, plus `--oversample 20000 --oversample-cap 50`: 1 epoch of 10,155,196 charts, 19,835 steps of 512 |
| Files here | `config.json` (arguments, data manifest, the oversampling report per yoga), `eval.json` (500k held-out), `eval-rare-test.json` (rare-yoga test set), `evals.jsonl` (every 2,000 steps, 20,480 held-out charts) |

The checkpoint is on the GB10 at `~/code/jyotishnet/runs/pretrain-2/checkpoint.pt`.

## Oversampling

Each training chart is seen once per epoch. A chart holding a rare yoga is seen
`round(min(50, 20000 / n))` times, where `n` is the number of training charts holding
the rarest yoga it has. This adds 155,196 repeats (1.6% of the epoch):

| Yoga | Training charts with it | Seen per epoch |
|---|---|---|
| Shakata (Nabhasa, *akriti*) | 121 | 6,050 |
| Vihaga | 115 | 5,750 |
| Gola | 440 | 19,800 |
| Gada | 672 | 20,160 |
| Kamala | 852 | 19,596 |
| Shringataka | 881 | 20,263 |
| Nala | 2,204 | 27,346 |
| Hala | 2,574 | 20,592 |
| Mala | 6,404 | 19,212 |

Rajju, Musala, Vapi and Yuga are also repeated, mostly because their charts often hold
a rarer yoga too.

## Rare-yoga test set

`data/synth/rare-test`: 30,000,000 charts generated with seed 3 (not used for training
or held-out), keeping only the 126,953 that hold at least one of the 13 yogas above
(`synth --keep ...`, 84 min on TERMSERVER). Both checkpoints were scored on it with the
same varga masking.

| Yoga | Charts in the test set | pretrain-1 recall | pretrain-2 recall |
|---|---|---|---|
| Shakata (*akriti*) | 328 | 95.43% | **100%** |
| Vihaga | 387 | 100% | 100% |
| Gola | 1,189 | 100% | 100% |
| Gada | 2,077 | 99.47% | **100%** |
| Kamala | 2,592 | 100% | 100% |
| Shringataka | 2,672 | 94.42% | **100%** |
| Nala | 6,573 | 100% | 100% |
| Hala | 7,913 | 98.33% | **100%** |
| Rajju | 17,420 | 100% | 100% |
| Mala | 19,042 | 98.58% | **99.64%** |
| Musala | 19,516 | 100% | 100% |
| Vapi | 28,935 | 99.97% | **100%** |
| Yuga | 61,891 | 100% | 100% |
| All 56 rules, every decision | | 99.962% | **99.997%** |
| All 56 decisions right in a whole chart | | 98.07% | **99.83%** |

False positives fell too: pretrain-1 calls Yuga present on 0.94% of these charts where
the engine does not (accuracy 99.063%); pretrain-2 makes no such errors (100%).

## Held-out set (500,000 charts)

| Measure | pretrain-1 | pretrain-2 | Gate |
|---|---|---|---|
| Yogas, each decision | 99.990% | 99.991% | ≥ 99.5%, passed |
| Hidden-varga placement | 99.839% | 99.843% | ≥ 99.5%, passed |
| All 56 yoga decisions right in a whole chart | 99.463% | 99.526% | not gated |
| Hala recall (124 charts) | 95.97% | 100% | |
| Mala recall (323 charts) | 99.38% | 100% | |
| Shubha Kartari on the Lagna (20,590) | 98.00% | 98.10% | |
| Papa Kartari on the Lagna (62,203) | 99.45% | 99.47% | |
| Shadbala, mean absolute error | 0.151 rupas | 0.152 rupas | |

The learning curve (in `evals.jsonl`) tracks pretrain-1's within noise at every eval.
The Kartari yogas did not move: they are common, so their errors are not a shortage of
examples. They need a look at the failing charts. That is the remaining yoga weakness.

## What this does and does not show

Oversampling by the rarest yoga a chart holds works for rare rules, and costs nothing
measurable on common ones at 1.6% extra data. The rare-test set is drawn from the same
generator as training, so it measures rare cases of the same distribution, not
real birth charts. As with pretrain-1, this is a check of representation against the
engine, not of prediction.
