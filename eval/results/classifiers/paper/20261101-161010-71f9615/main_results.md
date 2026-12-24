**Ticket classification on the synthetic test set (n=192, 9 classes). Accuracy and P/R/F1 without abstention; coverage, accuracy on answered and CW/answered (answered and wrong / answered) at the CV-chosen abstain rule 'CW/answered <= 5% (round 2)'. Keyword rules are author-informed (same author as the tickets).**

| Classifier | Acc | Macro-P | Macro-R | Macro-F1 | CV Macro-F1 | Threshold | Coverage | Acc (answered) | CW/answered | F1 unseen | F1 seen | Train ms/ticket | Predict ms/ticket | Size MB |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Majority class | 0.120 | 0.013 | 0.111 | 0.024 | 0.040 | 0.000 | 1.000 | 0.120 | 0.880 | 0.028 | 0.019 | 0.002 | 0.001 | 0.001 |
| Keyword rules (author-informed) | 0.734 | 0.797 | 0.754 | 0.712 | 0.797 | 0.670 | 0.823 | 0.791 | 0.209 | 0.713 | 0.913 | 0.000 | 0.059 | 0.001 |
| Naive Bayes | 0.417 | 0.434 | 0.405 | 0.399 | 0.302 | 0.990 | 0.438 | 0.619 | 0.381 | 0.347 | 0.764 | 0.056 | 0.023 | 0.553 |
| LogReg (TF-IDF word+char) | 0.526 | 0.575 | 0.551 | 0.494 | 0.324 | 0.190 | 0.068 | 1.000 | 0.000 | 0.398 | 0.977 | 0.451 | 0.150 | 1.083 |
| Linear SVM (cal.) | 0.500 | 0.592 | 0.518 | 0.468 | 0.314 | 0.900 | 0.021 | 1.000 | 0.000 | 0.364 | 0.925 | 0.587 | 0.155 | 2.792 |
| LogReg (TF-IDF char only) | 0.510 | 0.554 | 0.537 | 0.477 | 0.324 | 0.000 | 1.000 | 0.510 | 0.490 | 0.374 | 0.939 | 0.264 | 0.140 | 0.754 |
| e5-small + LogReg | 0.531 | 0.573 | 0.565 | 0.478 | 0.339 | 0.180 | 0.000 | - | - | 0.389 | 0.895 | 16.018 | 15.270 | 470.630 |
| e5-base + LogReg | 0.531 | 0.627 | 0.565 | 0.488 | 0.330 | 0.620 | 0.010 | 1.000 | 0.000 | 0.388 | 0.971 | 49.719 | 50.620 | 1112.204 |
| e5-small + kNN | 0.464 | 0.438 | 0.466 | 0.430 | 0.307 | 0.000 | 1.000 | 0.464 | 0.536 | 0.371 | 0.711 | 14.579 | 15.232 | 471.077 |
| e5-base + kNN | 0.500 | 0.505 | 0.509 | 0.483 | 0.311 | 0.000 | 1.000 | 0.500 | 0.500 | 0.410 | 0.785 | 49.077 | 50.490 | 1113.094 |
| Agreement vote (2 of 3) | 0.536 | 0.608 | 0.561 | 0.495 | 0.324 | 0.667 | 0.964 | 0.551 | 0.449 | 0.394 | 0.977 | 17.055 | 15.575 | 474.506 |
