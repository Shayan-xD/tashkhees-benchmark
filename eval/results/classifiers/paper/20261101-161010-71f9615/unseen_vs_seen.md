**No abstention: test tickets from scenarios never seen in training (n=160) vs scenarios also in training (n=32, incl. too-vague tickets).**

| Classifier | Acc unseen | F1 unseen | Acc seen | F1 seen | F1 gap |
|---|---|---|---|---|---|
| Majority class | 0.125 | 0.028 | 0.094 | 0.019 | -0.009 |
| Keyword rules (author-informed) | 0.694 | 0.713 | 0.938 | 0.913 | 0.200 |
| Naive Bayes | 0.356 | 0.347 | 0.719 | 0.764 | 0.417 |
| LogReg (TF-IDF word+char) | 0.438 | 0.398 | 0.969 | 0.977 | 0.578 |
| Linear SVM (cal.) | 0.419 | 0.364 | 0.906 | 0.925 | 0.561 |
| LogReg (TF-IDF char only) | 0.425 | 0.374 | 0.938 | 0.939 | 0.564 |
| e5-small + LogReg | 0.456 | 0.389 | 0.906 | 0.895 | 0.506 |
| e5-base + LogReg | 0.444 | 0.388 | 0.969 | 0.971 | 0.583 |
| e5-small + kNN | 0.419 | 0.371 | 0.688 | 0.711 | 0.340 |
| e5-base + kNN | 0.444 | 0.410 | 0.781 | 0.785 | 0.375 |
| Agreement vote (2 of 3) | 0.450 | 0.394 | 0.969 | 0.977 | 0.583 |
