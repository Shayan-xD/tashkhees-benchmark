**Abstain rule 'max utility +1/0/-2 (round 1)' on test tickets from scenarios never seen in training (n=160) vs scenarios also in training (n=32, incl. too-vague).**

| Classifier | Coverage unseen | Acc ans. unseen | CW/ans. unseen | Coverage seen | Acc ans. seen | CW/ans. seen |
|---|---|---|---|---|---|---|
| Majority class | 0.000 | - | - | 0.000 | - | - |
| Keyword rules (author-informed) | 0.875 | 0.743 | 0.257 | 0.969 | 0.935 | 0.065 |
| Naive Bayes | 0.500 | 0.487 | 0.512 | 0.781 | 0.840 | 0.160 |
| LogReg (TF-IDF word+char) | 0.000 | - | - | 0.000 | - | - |
| Linear SVM (cal.) | 0.125 | 0.550 | 0.450 | 0.281 | 1.000 | 0.000 |
| LogReg (TF-IDF char only) | 0.000 | - | - | 0.000 | - | - |
| e5-small + LogReg | 0.000 | - | - | 0.000 | - | - |
| e5-base + LogReg | 0.194 | 0.677 | 0.323 | 0.500 | 1.000 | 0.000 |
| e5-small + kNN | 1.000 | 0.419 | 0.581 | 1.000 | 0.688 | 0.312 |
| e5-base + kNN | 1.000 | 0.444 | 0.556 | 1.000 | 0.781 | 0.219 |
| Agreement vote (2 of 3) | 0.956 | 0.464 | 0.536 | 1.000 | 0.969 | 0.031 |
