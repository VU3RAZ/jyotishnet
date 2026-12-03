# ensemble-1: birth-window ensemble and stability scores (M6)

**Result: stability scores track the actual flip rates (the M6 gate). Over the
conclusions that are not unanimous, the stated stability is within 0.7 points of the
true rate for the yogas and within 2.4 points for the Lagna in D1 to D12. Graha signs
are within 2 points except for the handful of unstable D1-D4 placements at AA (34-129
cases, about 3 points). D1 dignity is within 1.3 to 4.7 points (only a few hundred
unstable cases, so noisy). The one real bias: a Lagna that passes through several signs
inside the window (D16 to D60 at B and C, D60 from A) is stated 2.4 to 5.8 points too
confident, at stabilities that are shown as unstable anyway. pretrain-7's 16 votes give
the same stability as the engine's to within 0.01 points.**

Code: `jyotishnet_model/ensemble.py` (commits `9add83d`, `934aa72`). Data:
`data/synth/ensemble` (20,000 charts, seed 50, 10 min on TERMSERVER). Model:
`runs/pretrain-7/checkpoint.pt`. Results: `eval.json` here.

## Method

- Window from the birth-time rating, as the design: AA ±2 min, A ±5, B ±15, C ±30.
- **Ensemble:** the chart at K = 16 times, the midpoints of 16 equal slices of the
  window (deterministic: the same chart always gives the same ensemble).
- **Stability** of a conclusion: the share of the 16 giving the modal answer
  ("D9 Lagna 9/16").
- **Truth:** for each chart, 16 more charts at times drawn uniformly over the window,
  labelled by Layer 0. A conclusion is right at a true time if Layer 0 gives the modal
  answer there.
- **Calibration:** conclusions pooled by stability level; at level s/16 the share right
  should be s/16. Reported as the calibration error over the conclusions that are not
  16/16 (most conclusions are 16/16 and right, which would hide the rest).
- Conclusions: the Lagna sign in each of the 13 vargas, the nine grahas' signs in each
  varga, the 56 yogas, D1 dignity of the seven grahas. The network's votes on the same
  16 charts are scored for the yogas and dignity (varga signs are inputs, not outputs).

## How much changes inside the window (Layer 0)

Share of charts where the conclusion is not unanimous / share of true times at which it
differs from the modal answer (the flip rate):

| Rating | D1 Lagna | D9 Lagna | D10 Lagna | D30 Lagna | D60 Lagna | Any yoga* | Graha in D60* |
|---|---|---|---|---|---|---|---|
| AA ±2 min | 3% / 1% | 28% / 8% | 29% / 8% | 16% / 4% | 100% / 48% | 0.4% / 0.1% | 1.0% / 0.3% |
| A ±5 min | 8% / 2% | 67% / 19% | 70% / 20% | 39% / 10% | 100% / 78% | 0.9% / 0.3% | 2.5% / 0.7% |
| B ±15 min | 24% / 6% | 100% / 52% | 99% / 54% | 91% / 31% | 100% / 89% | 2.7% / 0.7% | 7.6% / 2.0% |
| C ±30 min | 46% / 13% | 100% / 75% | 100% / 74% | 100% / 54% | 100% / 91% | 5.4% / 1.5% | 14.4% / 4.0% |

\* per yoga decision and per graha placement.

## Calibration (points of error over non-unanimous conclusions)

| Rating | D1 Lagna | D9 Lagna | D30 Lagna | D60 Lagna | Graha signs, D9 / D60 | Yogas, engine / model | Dignity, engine / model |
|---|---|---|---|---|---|---|---|
| AA | 0.6 | 0.3 | 0.5 | 0.6 | 1.7 / 0.5 | 0.60 / 0.59 | 4.7 / 4.7 |
| A | 0.5 | 0.2 | 0.2 | 2.3 | 0.4 / 0.5 | 0.66 / 0.66 | 3.0 / 3.0 |
| B | 0.3 | 0.6 | 0.3 | 3.4 | 0.5 / 0.2 | 0.27 / 0.26 | 1.3 / 1.3 |
| C | 0.3 | 2.0 | 0.7 | 5.8 | 0.3 / 0.2 | 0.20 / 0.20 | 2.1 / 2.1 |

Dignity is almost never unstable (under 0.2% of decisions; 289 at C), so its levels are
small and noisy. The yogas at C, model votes (engine within 0.0002 at every level):

| Stability | 8/16 | 9/16 | 10/16 | 11/16 | 12/16 | 13/16 | 14/16 | 15/16 | 16/16 |
|---|---|---|---|---|---|---|---|---|---|
| Decisions | 4,341 | 8,018 | 7,859 | 8,353 | 8,097 | 7,962 | 7,817 | 7,901 | 1,059,652 |
| Right at a true time | 49.9% | 56.7% | 62.7% | 68.5% | 75.2% | 81.3% | 87.3% | 93.6% | 99.99% |
| Stability | 50.0% | 56.3% | 62.5% | 68.8% | 75.0% | 81.3% | 87.5% | 93.8% | 100% |

The one systematic miss: when the window covers many signs (D60 for A to C, D9 and D10
for C), the modal sign is the largest of several nearly equal counts, so its share is
optimistic (D60 at C: 2/16 = 12.5% stated, 9% right). Those conclusions are at 2-7/16 and
are shown as uncertain or hidden in any case.

## What this means

- The 16-chart ensemble is a faithful uncertainty measure: a stated 12/16 is right about
  75% of the time, as it should be.
- The network adds nothing to the stability of these conclusions: it reproduces Layer 0
  on each of the 16 charts (pretrain-7), so its votes equal the engine's. In
  interpretation mode the stability can come from the engine's ensemble directly.
- Not done here: the design's **reliability gate** (a learned per-varga weight from its
  ensemble stability) and **jitter training**. With labels from Layer 0 at the recorded
  time, they have nothing to learn that the vote does not already give; they matter
  when the labels are uncertain themselves (stage 3 annotations, M8 dated events). They
  should be built and trained with that data.
