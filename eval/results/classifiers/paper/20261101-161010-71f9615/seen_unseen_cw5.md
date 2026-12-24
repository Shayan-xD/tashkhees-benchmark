**Abstain rule 'CW/answered <= 5% (round 2)' on test tickets from scenarios never seen in training (n=160) vs scenarios also in training (n=32, incl. too-vague).**

| Classifier | Coverage unseen | Acc ans. unseen | CW/ans. unseen | Coverage seen | Acc ans. seen | CW/ans. seen |
|---|---|---|---|---|---|---|
| Majority class | 1.000 | 0.125 | 0.875 | 1.000 | 0.094 | 0.906 |
| Keyword rules (author-informed) | 0.812 | 0.754 | 0.246 | 0.875 | 0.964 | 0.036 |
| Naive Bayes | 0.406 | 0.508 | 0.492 | 0.594 | 1.000 | 0.000 |
| LogReg (TF-IDF word+char) | 0.056 | 1.000 | 0.000 | 0.125 | 1.000 | 0.000 |
| Linear SVM (cal.) | 0.000 | - | - | 0.125 | 1.000 | 0.000 |
| LogReg (TF-IDF char only) | 1.000 | 0.425 | 0.575 | 1.000 | 0.938 | 0.062 |
| e5-small + LogReg | 0.000 | - | - | 0.000 | - | - |
| e5-base + LogReg | 0.006 | 1.000 | 0.000 | 0.031 | 1.000 | 0.000 |
| e5-small + kNN | 1.000 | 0.419 | 0.581 | 1.000 | 0.688 | 0.312 |
| e5-base + kNN | 1.000 | 0.444 | 0.556 | 1.000 | 0.781 | 0.219 |
| Agreement vote (2 of 3) | 0.956 | 0.464 | 0.536 | 1.000 | 0.969 | 0.031 |
