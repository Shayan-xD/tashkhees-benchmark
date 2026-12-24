**Test tickets from scenarios never seen in training (n=160) vs scenarios also in training (n=32, incl. too-vague tickets).**

| Classifier | Acc unseen | F1 unseen | CW unseen | Acc seen | F1 seen | CW seen |
|---|---|---|---|---|---|---|
| Majority class | 0.125 | 0.028 | 0.000 | 0.094 | 0.019 | 0.000 |
| Keyword rules | 0.694 | 0.713 | 0.225 | 0.938 | 0.913 | 0.062 |
| Naive Bayes | 0.356 | 0.347 | 0.256 | 0.719 | 0.764 | 0.125 |
| LogReg (TF-IDF) | 0.438 | 0.398 | 0.000 | 0.969 | 0.977 | 0.000 |
| Linear SVM (cal.) | 0.419 | 0.364 | 0.056 | 0.906 | 0.925 | 0.000 |
| Embeddings + LogReg | 0.456 | 0.389 | 0.000 | 0.906 | 0.895 | 0.000 |
