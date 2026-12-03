# pretrain-7: kakshya input for the temporal encoder (M5)

**Result: kakshya goes from 90.4% to 99.9999%, and every temporal answer is right on
99.66% of dates (pretrain-6: 49.1%). What is left is the running pratyantardasha
(99.66%). Stage-1 scores held or improved, so no rollback.**

pretrain-6 left one weak stage-2 task: whether a transit's kakshya lord gave a bindu.
Its transit tokens could not see the 3°45' kakshya boundaries or the natal prastara
table. Commit `9376d05` gives each transit token two more inputs, both computed from the
chart records already stored (no data regenerated; checked against the engine's
gochara in `tests/test_temporal.py`):

- its kakshya (which eighth of its sign it is in), as an embedding;
- for the seven grahas, the natal prastara row for the transit sign: which of the eight
  contributors gave a bindu there, in kakshya-lord order (Saturn, Jupiter, Mars, Sun,
  Venus, Mercury, Moon, Lagna).

Both new layers start at zero, so the model loaded from pretrain-6 starts out unchanged.

| | |
|---|---|
| Dates | 3 Dec 2026, 18:24 to about 20:25 IST (1.95 h training plus final scoring) |
| Machine | GB10 (DellPromax), `torch.compile`, bf16 autocast, ~768 charts/s |
| Code | commit `9376d05` (engine 1.1.0) |
| Model | `StageTwoModel`, 11.81M parameters; init from `runs/pretrain-6/checkpoint.pt` (283 of 286 tensors; the 3 new ones start at zero; none skipped) |
| Data and training | as pretrain-6, but half an epoch (10,506 steps of 512) at lr 1e-4 instead of 3e-4 |
| Files here | `config.json`, `eval.json`, `eval-rare-test.json`, `evals.jsonl` |

The checkpoint is on the GB10 at `~/code/jyotishnet/runs/pretrain-7/checkpoint.pt`.

## Held-out set (500,000 charts, one date each)

| Measure | pretrain-6 | pretrain-7 |
|---|---|---|
| Kakshya lord gave a bindu | 90.42% | **99.9999%** |
| Every temporal answer right for a date | 49.15% | **99.66%** |
| Running maha / antar / pratyantar lord | 99.999 / 99.989 / 99.617% | 99.999 / 99.990 / 99.660% |
| Masked dasha lords | 99.9993% | 99.9996% |
| Transit good house, vedha, tara, Saturn's phase | 100% | 100% |
| Yogas, each decision | 99.9992% | 99.9994% |
| Wrong yoga decisions at logit 0 | 215 | 172 |
| All 56 yoga decisions right in a whole chart | 99.959% | 99.968% |
| Hidden-varga placement | 99.876% | 99.939% |
| Shubha / Papa Kartari on the Lagna recall | 99.79 / 99.94% | 99.83 / 99.95% |
| Shadbala, mean absolute error | 0.1447 rupas | 0.1444 |

| Rare-yoga test (126,953 charts) | pretrain-6 | pretrain-7 |
|---|---|---|
| Wrong yoga decisions at logit 0 | 15 | 16 |
| All 56 decisions right in a whole chart | 99.988% | 99.987% |
| Mala recall (19,042 charts) | 99.95% | 99.95% |
| Hidden-varga placement | 99.877% | 99.943% |

The rare-yoga test is unchanged within noise (one decision). Placement improved most,
from the extra training at a low learning rate.

## Learning curve (20,480 held-out charts per point)

| Step | Hours | Kakshya | Date exact | Pratyantar | Whole chart | Placement |
|---|---|---|---|---|---|---|
| 2,000 | 0.38 | 99.65% | 96.75% | 99.17% | 99.91% | 99.855% |
| 4,000 | 0.74 | 99.99% | 99.18% | 99.23% | 99.80% | 99.872% |
| 6,000 | 1.11 | 100% | 99.43% | 99.43% | 99.93% | 99.915% |
| 8,000 | 1.48 | 100% | 99.60% | 99.60% | 99.96% | 99.932% |
| 10,506 | 1.95 | 100% | 99.66% | 99.66% | 99.97% | 99.946% |

Kakshya was solved within 4,000 steps. From step 6,000 every wrong date is a wrong
pratyantardasha.

## Reading this

The kakshya ceiling in pretrain-6 was a missing input, not a capacity limit. The
pratyantardasha (99.66%) is now the only stage-2 error. It has no token of its own, so
the model places the query inside the antardasha from the time features; near a
pratyantar boundary that takes resolution of days. Giving pratyantardasha tokens or
the elapsed fraction of the running antardasha would likely close it, but in a real
chart a few days is well within birth-time uncertainty, so it is not worth a run on its
own. Stage 2 on the default school config is done; stage 3 (real events) or other
school configs are next.
