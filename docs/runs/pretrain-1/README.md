# pretrain-1: first stage-1 pretraining run (M5)

**Result: the phase 2 gate passed.** On 500,000 held-out charts the encoder agrees with
the engine on 99.990% of yoga decisions and 99.839% of hidden-varga placements (gate:
99.5% each).

| | |
|---|---|
| Dates | 1 Dec 2026 23:30 IST to 2 Dec 2026 05:34 IST (6.05 h) |
| Machine | GB10 (DellPromax), `torch.compile`, bf16 autocast, about 450 charts/s |
| Code | commit `78200c6` (engine 1.1.0) |
| Model | `PretrainModel`, 7.08M parameters: graph encoder d = 256, 6 layers, 8 heads; 2 cross-varga layers; raw branch only (`use_derived=False`) |
| Data | training: 10,000,000 synthetic charts (seed 1); held-out: 500,000 (seed 2); default `SchoolConfig` (whole-sign, decision #1) |
| Training | 1 epoch, 19,532 steps of 512 charts; AdamW 3e-4, cosine decay after a 2% warm-up, weight decay 0.01, gradient clip 1.0; varga masking p = 0.15; edge dropout 0.15; dropout 0.1 |
| Files here | `config.json` (run arguments and data manifest), `eval.json` (final held-out results with per-yoga recall), `evals.jsonl` (the eval every 2,000 steps, on 20,480 held-out charts), `eval-rare-test.json` (scored afterwards on the rare-yoga test set, see pretrain-2) |

The checkpoint (28 MB) is on the GB10 at `~/code/jyotishnet/runs/pretrain-1/checkpoint.pt`.

## Final evaluation (500,000 held-out charts)

| Measure | Result | Gate |
|---|---|---|
| Yogas: each of 56 rules in each chart (present, and cancelled where present) | **99.990%** | ≥ 99.5%, passed |
| Hidden-varga placement: sign of each graha in a masked varga | **99.839%** | ≥ 99.5%, passed |
| All 56 yoga decisions right in a whole chart | 99.463% | not gated |
| D1 dignity (seven grahas) | 100% | not gated |
| Baladi avastha | 99.999% | not gated |
| Jagradadi avastha | 100% | not gated |
| BAV bindus (rounded) | 100% | not gated |
| Shadbala, mean absolute error per part | 0.151 rupas | reported only (Kala bala needs time lords the record does not carry) |

## Learning curve (20,480 held-out charts per point)

| Step | Hours | Yogas | Hidden-varga placement | Whole chart right |
|---|---|---|---|---|
| 2,000 | 0.63 | 94.395% | 99.079% | 2.7% |
| 4,000 | 1.25 | 97.989% | 99.680% | 29.7% |
| 6,000 | 1.87 | 99.300% | 99.761% | 67.4% |
| 8,000 | 2.48 | 99.816% | 99.792% | 90.3% |
| 10,000 | 3.10 | 99.934% | 99.819% | 96.4% |
| 12,000 | 3.72 | 99.966% | 99.819% | 98.1% |
| 14,000 | 4.33 | 99.982% | 99.825% | 99.0% |
| 16,000 | 4.95 | 99.987% | 99.829% | 99.3% |
| 18,000 | 5.57 | 99.990% | 99.837% | 99.5% |
| 19,532 | 6.05 | 99.990% | 99.838% | 99.5% |

Both gated measures were past 99.5% by step 8,000 (2.5 h). After about step 16,000 the
curve is flat: a second epoch at this learning-rate schedule would add little; the
remaining errors are concentrated in a few yogas.

## Weakest yogas (recall on charts where the engine finds the yoga)

| Yoga | Charts with it (of 500,000) | Recall |
|---|---|---|
| Hala (Nabhasa) | 124 | 95.97% |
| Shubha Kartari on the Lagna | 20,590 | 98.00% |
| Mala (Nabhasa) | 323 | 99.38% |
| Papa Kartari on the Lagna | 62,203 | 99.45% |
| Raja yoga, kendra-trikona lords | 432,005 | 99.91% |
| All other 51 rules | | ≥ 99.97% |

- **Rare yogas.** Hala and Mala are short of examples (about 2,500 and 6,500 in the
  10M training charts). Four Nabhasa yogas are rarer still: Shakata 2, Vihaga 5, Gola 27,
  Gada 28 in the held-out set. All four scored 100%, but on so few charts that says
  little. pretrain-2 oversampled them; on a rare-yoga test set pretrain-1 scores as low
  as 94.4% (Shringataka), pretrain-2 100% (`eval-rare-test.json` here and
  `../pretrain-2/`).
- **Kartari on the Lagna.** Common, yet the weakest common yogas. Both depend on which
  grahas sit in the 12th and 2nd from the Lagna, which the model sees through the bhava
  nodes. Worth a look at the errors before adding data.

## What this does and does not show

It shows that the encoder represents the chart well enough to recover Layer 0's
yogas, dignities, avasthas and Ashtakavarga, and to place grahas in a varga it cannot
see. It is a check of representation against a deterministic engine, not of
prediction: no life events are involved at this stage. All charts use the default
school settings; other `SchoolConfig`s are untested.

## Training speed after this run (2 Dec 2026)

pretrain-1 ran at about 450 charts/s. Profiling the compiled step on the GB10
(`tools/bench_pretrain.py --compile --profile`) showed the GPU bound by memory traffic,
not arithmetic; the data loader (12 workers) makes about 5,000 charts/s, so it is not the
limit. Changes, each measured on the same batches (charts/s of the GPU step):

| Change | charts/s | ms/step |
|---|---|---|
| pretrain-1 code (`torch.compile`) | 481 | 1,065 |
| All layers' attention biases in one bf16 pass; cross-varga attention on the plain SDPA path (flash kernels are poor for 13-long sequences) | 529 | 969 |
| Graph attention written out, so its backward stays in bf16 | 568 | 902 |
| Residual stream in bf16 under autocast | 655 | 781 |
| Bias as one matmul instead of `einsum` | 657 | 779 |

In a real training run the loop makes about 628 charts/s (pretrain-1: 452), so an epoch
of 10M charts takes about 4.4 h instead of 6.05 h. The changes keep the parameter names
and the maths: the pretrain-1 checkpoint scores the same on held-out charts with the
new code (yogas 99.990%, placement 99.837% on 20,480 charts).

Measured and not done: dropout 0 instead of 0.1 gives only 4% more; CUDA graphs would
save under 1% with steps this long; building edges on the GPU instead of the loader
would recover at most the 4-5% gap between the loop and the bare step. The larger
remaining cost is the 37 tokens per varga graph, 24 of them bhava and rashi nodes: a
schema change, so it is a suggestion for the design doc, not a change made here.
