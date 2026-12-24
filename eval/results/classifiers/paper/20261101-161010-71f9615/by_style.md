**Accuracy (no abstention) and CW/answered (rule 'CW/answered <= 5% (round 2)') by writing style. n per group: angry=38, detailed=48, short=47, typos=28, vague=31.**

| Classifier | Acc angry | Acc detailed | Acc short | Acc typos | Acc vague | CW/ans. angry | CW/ans. detailed | CW/ans. short | CW/ans. typos | CW/ans. vague |
|---|---|---|---|---|---|---|---|---|---|---|
| Majority class | 0.132 | 0.104 | 0.149 | 0.107 | 0.097 | 0.868 | 0.896 | 0.851 | 0.893 | 0.903 |
| Keyword rules (author-informed) | 0.789 | 0.812 | 0.809 | 0.607 | 0.548 | 0.129 | 0.088 | 0.154 | 0.292 | 0.433 |
| Naive Bayes | 0.237 | 0.500 | 0.532 | 0.429 | 0.323 | 0.600 | 0.364 | 0.300 | 0.222 | 0.429 |
| LogReg (TF-IDF word+char) | 0.500 | 0.646 | 0.574 | 0.429 | 0.387 | 0.000 | 0.000 | 0.000 | 0.000 | - |
| Linear SVM (cal.) | 0.421 | 0.542 | 0.574 | 0.500 | 0.419 | - | 0.000 | 0.000 | - | - |
| LogReg (TF-IDF char only) | 0.474 | 0.604 | 0.596 | 0.393 | 0.387 | 0.526 | 0.396 | 0.404 | 0.607 | 0.613 |
| e5-small + LogReg | 0.500 | 0.625 | 0.553 | 0.500 | 0.419 | - | - | - | - | - |
| e5-base + LogReg | 0.553 | 0.625 | 0.532 | 0.500 | 0.387 | - | - | 0.000 | - | - |
| e5-small + kNN | 0.474 | 0.521 | 0.447 | 0.464 | 0.387 | 0.526 | 0.479 | 0.553 | 0.536 | 0.613 |
| e5-base + kNN | 0.553 | 0.562 | 0.468 | 0.536 | 0.355 | 0.447 | 0.438 | 0.532 | 0.464 | 0.645 |
| Agreement vote (2 of 3) | 0.500 | 0.646 | 0.553 | 0.500 | 0.419 | 0.486 | 0.340 | 0.422 | 0.481 | 0.586 |
