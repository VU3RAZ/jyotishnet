# Classical reading pilot: BPHS lords in houses (4 Dec 2026)

Engine: `jyotishnet_engine.classical` matches the 144 verse cards of
`rules/classical/bphs_24_bhavesha.yaml` (Santhanam 24 = Jha 25). Writer:
Qwen3.8-27B (Q5_K_M, llama.cpp `llamacpp-qwen38` on the GB10, temperature 0.3).
Script: `tools/classical_reading.py --golden <name>`; full outputs (matches,
prompt, reading, check) are kept in the private corpus folder (`runs/classical-3`).

The model gets only the results the engine matched and may show (handling `show`,
not cancelled by verse 146, no technical-only topic), grouped by topic with each
card's weight (lord's strength, verses 145-148). The checker rejects a sentence
without a citation, a citation of a card that did not match, forbidden words
(death, illness, injury, accidents, sex of a child) and, for a sentence citing one
card, a weight stated wrongly.

| Chart | Cards matched | Cards to write from | Sentences | Cards cited | Problems | Time |
| --- | --- | --- | --- | --- | --- | --- |
| aurobindo_ghosh | 12 | 11 | 15 | 100% | 0 | 66 s |
| mahatma_gandhi | 12 | 11 | 17 | 100% | 0 | 62 s |
| pandit_b_v_raman | 12 | 12 | 14 | 100% | 0 | 74 s |
| ramakrishna_paramhansa | 12 | 11 | 17 | 100% | 0 | 75 s |
| maharshi_mahesh_yogi | 12 | 10 | 17 | 100% | 0 | 72 s |

## What the runs showed

- Run 1 (first prompt): every statement repeated under each of its topics, and
  contrasts invented across topics. Fix: each statement under its main topic only;
  contrasts only for opposite readings within a topic.
- Run 2: natural prose, but merged sentences lost weights (a full-strength verse
  folded into "to a moderate degree"); a technical-only topic (health) was written
  up. Fixes: merge only statements of the same weight and reading; results touching
  a technical-only topic are left out (`classical.for_reading`); weight check added.
- Run 3 (below): all checks pass on the five charts; the prose is plain and
  list-like. About 65-75 s per chart, most of it the model's reasoning (about
  2,600 tokens, budget 2,048 for thinking).
- Limits of the content, not the model: one chapter gives single-factor verses, so
  a reading states each verse as it stands (Gandhi: "hostile to the gods and the
  religious", BPHS 24.85, 8th lord in the Lagna, at full strength). Weighing across
  chapters and other factors (yogas, aspects, dashas) is the next step; the
  reviewer has to sign off the cards' wording and handling (DECISIONS #25).

## Run 3 readings

### aurobindo_ghosh

#### Personality and temperament
The texts indicate the native tends to be adventurous and shrewd to a moderate degree [bphs.24.38]. The native tends to be virtuous, charming and learned [bphs.24.97].

#### Fame and reputation
The texts indicate the native tends to be famous, rich, honoured, bold and virtuous, and fortunate, honoured by those in power and by the public [bphs.24.61, bphs.24.97].

#### Accumulated wealth
The native tends to be wealthy and proud [bphs.24.14]. The texts indicate pleasures, wealth of every kind, family life and honour to a moderate degree [bphs.24.38]. The texts indicate wealth that grows day by day only slightly [bphs.24.109]. The texts indicate wealth and accomplishments of every kind to a moderate degree [bphs.24.122].

#### Marriage quality
The texts indicate friction with the spouse, anger, and unhappiness to a moderate degree [bphs.24.78].

#### Children (fertility only)
The texts indicate happiness from children only slightly [bphs.24.49].

#### School and higher education
The texts indicate the native tends to be learned only slightly [bphs.24.49]. The texts indicate the native tends to be learned, famous, and a poet only slightly [bphs.24.109].

#### Litigation, enemies and competition
The texts read in opposite ways, indicating trouble from enemies to a moderate degree and also overcoming enemies to a moderate degree [bphs.24.6, bphs.24.90]. The native tends to be at odds with his own people [bphs.24.61].

#### Spiritual practice
The texts indicate the native tends to be charitable, religious and happy to a moderate degree [bphs.24.122]. The texts indicate the native tends to spend on auspicious deeds, religious, to a moderate degree [bphs.24.134].

### mahatma_gandhi

#### Personality and temperament
The native tends to be intelligent but restless [bphs.24.1]. To a moderate degree, the native is at odds with the family and hard-hearted [bphs.24.13]. To a moderate degree, the native was unhappy in boyhood and is happy late in life [bphs.24.31]. To a moderate degree, the native is adventurous and shrewd [bphs.24.38]. To a moderate degree, the native is skilful but lacking courage [bphs.24.73].

#### Fame and reputation
To a moderate degree, the native tends to be head of a family, honoured, attached to the spouse, and famous [bphs.24.50]. To a moderate degree, the native tends to be famous, virtuous, honoured, bold, and wealthy [bphs.24.67]. To a moderate degree, the native tends to be fortunate and honoured by those in power and by the public [bphs.24.97].

#### Accumulated wealth
To a moderate degree, the native tends to have pleasures, wealth of every kind, family life, and honour [bphs.24.38].

#### Career direction
To a moderate degree, the native tends to work for others [bphs.24.13]. To a moderate degree, the native is drawn to government service [bphs.24.31]. The native tends to be skilful in all work, brave, truthful, and devoted to elders [bphs.24.118].

#### Marriage quality
To a moderate degree, the native tends to have little happiness from marriage [bphs.24.67].

#### Children (fertility only)
To a moderate degree, the native tends to have children and wealth [bphs.24.13]. To a moderate degree, the native tends to have many children and wealth [bphs.24.50].

#### Foreign travel and settlement
To a moderate degree, the native tends to have friends among foreigners [bphs.24.132].

#### Spiritual practice
The texts indicate opposite tendencies: the native is hostile to the gods and the religious, while to a moderate degree the native spends on good deeds [bphs.24.85, bphs.24.132].

### pandit_b_v_raman

#### Personality and temperament
The texts indicate a moderate tendency to be virtuous and charming, helpful to others, virtuous, truthful and righteous, eloquent, high-minded, virtuous, religious, intelligent, truthful and self-controlled, while also a moderate tendency to be silent in assemblies and a full tendency to be a gossip, jealous and restless; these readings pull in opposite ways [bphs.24.4, bphs.24.43, bphs.24.55, bphs.24.64, bphs.24.115, bphs.24.130].  
They indicate a moderate tendency to be unhappy in boyhood and happy late in life [bphs.24.31].

#### Fame and reputation
The texts indicate a moderate tendency to be honoured, learned and wealthy [bphs.24.22].  
They indicate a moderate tendency to be honoured and very religious [bphs.24.55].  
They indicate a moderate tendency to be virtuous and famous [bphs.24.103].

#### Accumulated wealth
The texts indicate a tendency to be intelligent and very rich [bphs.24.64].

#### Career direction
The texts indicate a moderate tendency to be drawn to government service and honoured by those in power, while also a moderate tendency toward a downfall in business; these readings pull in opposite ways [bphs.24.31, bphs.24.91, bphs.24.130].

#### Marriage quality
The texts indicate a moderate tendency toward friction with the spouse, anger, and unhappiness, while also a moderate tendency toward happiness after marriage and happiness from the spouse; these readings pull in opposite ways [bphs.24.78, bphs.24.103, bphs.24.115].

#### Children (fertility only)
The texts indicate a moderate tendency toward little happiness from children, while also a moderate tendency toward happiness from children; these readings pull in opposite ways [bphs.24.22, bphs.24.55].

#### Mother
The texts indicate a tendency toward little happiness from the mother [bphs.24.64].

#### Siblings
The texts indicate a moderate tendency toward many brothers [bphs.24.4].

#### Property and land
The texts indicate a moderate tendency to give up the inheritance [bphs.24.43].  
They indicate a moderate tendency to be without land, vehicles or house [bphs.24.136].

#### School and higher education
The texts indicate a moderate tendency to be highly educated [bphs.24.43].

### ramakrishna_paramhansa

#### Personality and temperament
The texts indicate the native tends to be adventurous and shrewd [bphs.24.38]. The native tends to be skilful, but lacks courage to a moderate degree [bphs.24.73]. The native tends to be anxious despite being skilful [bphs.24.120].

#### Fame and reputation
The native tends to be famous, rich, honoured, bold and virtuous to a moderate degree [bphs.24.61].

#### Accumulated wealth
The wealth statements read opposite ways: the native tends to be wealthy, with the children too intent on earning to a moderate degree, while also tending to spend on wrong deeds [bphs.24.17, bphs.24.36]. The native tends to have pleasures, wealth of every kind, family life and honour [bphs.24.38]. The native tends to have expenses through those in power [bphs.24.120].

#### Marriage quality
The native tends to be blessed with a spouse, children and wealth [bphs.24.9]. The native tends to have fortune through a woman or the wife [bphs.24.36]. The native tends to have happiness from a spouse and children [bphs.24.98].

#### Children (fertility only)
The native tends to have happiness from children to a moderate degree [bphs.24.49]. The native tends to have children who are happy, educated and virtuous to a moderate degree [bphs.24.125].

#### Father
The texts indicate a difficult father [bphs.24.36].

#### School and higher education
The native tends to be learned to a moderate degree [bphs.24.49]. The native tends to be a scholar, liked by all and wealthy [bphs.24.98].

#### Litigation, enemies and competition
The texts indicate that the litigation statements read opposite ways: the native tends to be at odds with his own people to a moderate degree, while also tending to fear enemies [bphs.24.61, bphs.24.120].

#### Spiritual practice
The spiritual statements read opposite ways: the native tends to be hostile to the gods and the religious to a moderate degree, while also tending to be religious and happy to a moderate degree [bphs.24.85, bphs.24.125].

### maharshi_mahesh_yogi

#### Personality and temperament
The texts indicate a tendency to be happy, wealthy and intelligent to a moderate degree, while also indicating a tendency to be anxious despite being skilful to a moderate degree, so these statements read opposite ways [bphs.24.28, bphs.24.120]. They also indicate a tendency to be virtuous, charming and learned to a moderate degree [bphs.24.97]. The texts plainly indicate a tendency to be sincere, rich, happy, even-minded, a poet and eloquent [bphs.24.121].

#### Fame and reputation
The texts indicate a tendency to be famous, rich, honoured, bold and virtuous to a moderate degree [bphs.24.61]. They also indicate a tendency to be fortunate and honoured by those in power and by the public to a moderate degree [bphs.24.97].

#### Earned income
The texts plainly indicate a tendency toward constant gains [bphs.24.121].

#### Accumulated wealth
The texts indicate a tendency to spend on wrong deeds to a moderate degree [bphs.24.96]. They also indicate a tendency to have expenses through those in power to a moderate degree [bphs.24.120].

#### Career direction
The texts indicate a moderate tendency to work as a physician [bphs.24.19].

#### Marriage quality
The texts indicate a tendency toward a difficult spouse to a moderate degree [bphs.24.28]. They also indicate little happiness in marriage and an unruly spouse to a moderate degree [bphs.24.80].

#### Mother
The texts plainly indicate happiness from the mother, while also indicating little happiness from the mother to a moderate degree, so these statements read opposite ways [bphs.24.37, bphs.24.136].

#### Property and land
The texts plainly indicate a tendency toward ornaments, land and vehicles [bphs.24.37]. They also indicate a tendency to be without land, vehicles or house to a moderate degree [bphs.24.136].

#### School and higher education
The texts plainly indicate a tendency toward learning and virtue [bphs.24.37].

#### Litigation, enemies and competition
The texts indicate a tendency to be at odds with his own people to a moderate degree [bphs.24.61]. They also indicate a tendency toward fear of enemies to a moderate degree [bphs.24.120].
