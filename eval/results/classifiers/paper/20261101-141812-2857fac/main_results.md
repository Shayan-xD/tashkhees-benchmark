**Ticket classification on the synthetic test set (n=192, 9 classes). Accuracy and P/R/F1 without abstention; abstain metrics at the CV-chosen threshold.**

| Classifier | Acc | Macro-P | Macro-R | Macro-F1 | Threshold | Abstain | Acc (answered) | Conf.-wrong | F1 unseen | F1 seen | Train ms/ticket | Predict ms/ticket | Size MB |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Majority class | 0.120 | 0.013 | 0.111 | 0.024 | 0.250 | 1.000 | - | 0.000 | 0.028 | 0.019 | 0.004 | 0.001 | -0.000 |
| Keyword rules | 0.734 | 0.797 | 0.754 | 0.712 | 0.650 | 0.109 | 0.778 | 0.198 | 0.713 | 0.913 | 0.000 | 0.193 | 0.000 |
| Naive Bayes | 0.417 | 0.434 | 0.405 | 0.399 | 0.950 | 0.453 | 0.571 | 0.234 | 0.347 | 0.764 | 0.130 | 0.068 | -0.000 |
| LogReg (TF-IDF) | 0.526 | 0.575 | 0.551 | 0.494 | 0.250 | 1.000 | - | 0.000 | 0.398 | 0.977 | 1.355 | 0.763 | -0.000 |
| Linear SVM (cal.) | 0.500 | 0.592 | 0.518 | 0.468 | 0.800 | 0.849 | 0.690 | 0.047 | 0.364 | 0.925 | 1.998 | 0.471 | -0.000 |
| Embeddings + LogReg | 0.531 | 0.573 | 0.565 | 0.478 | 0.200 | 1.000 | - | 0.000 | 0.389 | 0.895 | 38.827 | 40.869 | 470.630 |
