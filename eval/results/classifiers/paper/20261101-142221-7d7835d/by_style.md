**Accuracy (no abstention) and confidently-wrong rate (at the chosen threshold) by writing style. n per group: angry=38, detailed=48, short=47, typos=28, vague=31.**

| Classifier | Acc angry | Acc detailed | Acc short | Acc typos | Acc vague | CW angry | CW detailed | CW short | CW typos | CW vague |
|---|---|---|---|---|---|---|---|---|---|---|
| Majority class | 0.132 | 0.104 | 0.149 | 0.107 | 0.097 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| Keyword rules | 0.789 | 0.812 | 0.809 | 0.607 | 0.548 | 0.132 | 0.083 | 0.149 | 0.286 | 0.452 |
| Naive Bayes | 0.237 | 0.500 | 0.532 | 0.429 | 0.323 | 0.316 | 0.292 | 0.149 | 0.214 | 0.194 |
| LogReg (TF-IDF) | 0.500 | 0.646 | 0.574 | 0.429 | 0.387 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| Linear SVM (cal.) | 0.421 | 0.542 | 0.574 | 0.500 | 0.419 | 0.026 | 0.042 | 0.085 | 0.036 | 0.032 |
| Embeddings + LogReg | 0.500 | 0.625 | 0.553 | 0.500 | 0.419 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
