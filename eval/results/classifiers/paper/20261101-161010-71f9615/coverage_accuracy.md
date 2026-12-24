**Coverage vs accuracy on answered tickets across abstain thresholds (test). For the agreement vote the 'probability' is the vote share (1/3, 2/3, 1).**

| Classifier | Threshold | Coverage | Acc (answered) | CW/answered | CW/all |
|---|---|---|---|---|---|
| Majority class | 0.000 | 1.000 | 0.120 | 0.880 | 0.880 |
| Majority class | 0.200 | 0.000 | - | - | 0.000 |
| Majority class | 0.300 | 0.000 | - | - | 0.000 |
| Majority class | 0.400 | 0.000 | - | - | 0.000 |
| Majority class | 0.500 | 0.000 | - | - | 0.000 |
| Majority class | 0.600 | 0.000 | - | - | 0.000 |
| Majority class | 0.700 | 0.000 | - | - | 0.000 |
| Majority class | 0.800 | 0.000 | - | - | 0.000 |
| Majority class | 0.900 | 0.000 | - | - | 0.000 |
| Keyword rules (author-informed) | 0.000 | 1.000 | 0.734 | 0.266 | 0.266 |
| Keyword rules (author-informed) | 0.200 | 1.000 | 0.734 | 0.266 | 0.266 |
| Keyword rules (author-informed) | 0.300 | 1.000 | 0.734 | 0.266 | 0.266 |
| Keyword rules (author-informed) | 0.400 | 0.995 | 0.733 | 0.267 | 0.266 |
| Keyword rules (author-informed) | 0.500 | 0.990 | 0.737 | 0.263 | 0.260 |
| Keyword rules (author-informed) | 0.600 | 0.896 | 0.779 | 0.221 | 0.198 |
| Keyword rules (author-informed) | 0.700 | 0.823 | 0.791 | 0.209 | 0.172 |
| Keyword rules (author-informed) | 0.800 | 0.766 | 0.782 | 0.218 | 0.167 |
| Keyword rules (author-informed) | 0.900 | 0.740 | 0.775 | 0.225 | 0.167 |
| Naive Bayes | 0.000 | 1.000 | 0.417 | 0.583 | 0.583 |
| Naive Bayes | 0.200 | 1.000 | 0.417 | 0.583 | 0.583 |
| Naive Bayes | 0.300 | 0.995 | 0.419 | 0.581 | 0.578 |
| Naive Bayes | 0.400 | 0.969 | 0.419 | 0.581 | 0.562 |
| Naive Bayes | 0.500 | 0.948 | 0.423 | 0.577 | 0.547 |
| Naive Bayes | 0.600 | 0.854 | 0.451 | 0.549 | 0.469 |
| Naive Bayes | 0.700 | 0.802 | 0.468 | 0.532 | 0.427 |
| Naive Bayes | 0.800 | 0.734 | 0.489 | 0.511 | 0.375 |
| Naive Bayes | 0.900 | 0.620 | 0.513 | 0.487 | 0.302 |
| LogReg (TF-IDF word+char) | 0.000 | 1.000 | 0.526 | 0.474 | 0.474 |
| LogReg (TF-IDF word+char) | 0.200 | 0.068 | 1.000 | 0.000 | 0.000 |
| LogReg (TF-IDF word+char) | 0.300 | 0.000 | - | - | 0.000 |
| LogReg (TF-IDF word+char) | 0.400 | 0.000 | - | - | 0.000 |
| LogReg (TF-IDF word+char) | 0.500 | 0.000 | - | - | 0.000 |
| LogReg (TF-IDF word+char) | 0.600 | 0.000 | - | - | 0.000 |
| LogReg (TF-IDF word+char) | 0.700 | 0.000 | - | - | 0.000 |
| LogReg (TF-IDF word+char) | 0.800 | 0.000 | - | - | 0.000 |
| LogReg (TF-IDF word+char) | 0.900 | 0.000 | - | - | 0.000 |
| Linear SVM (cal.) | 0.000 | 1.000 | 0.500 | 0.500 | 0.500 |
| Linear SVM (cal.) | 0.200 | 1.000 | 0.500 | 0.500 | 0.500 |
| Linear SVM (cal.) | 0.300 | 0.948 | 0.516 | 0.484 | 0.458 |
| Linear SVM (cal.) | 0.400 | 0.786 | 0.563 | 0.437 | 0.344 |
| Linear SVM (cal.) | 0.500 | 0.594 | 0.623 | 0.377 | 0.224 |
| Linear SVM (cal.) | 0.600 | 0.448 | 0.651 | 0.349 | 0.156 |
| Linear SVM (cal.) | 0.700 | 0.307 | 0.678 | 0.322 | 0.099 |
| Linear SVM (cal.) | 0.800 | 0.151 | 0.690 | 0.310 | 0.047 |
| Linear SVM (cal.) | 0.900 | 0.021 | 1.000 | 0.000 | 0.000 |
| LogReg (TF-IDF char only) | 0.000 | 1.000 | 0.510 | 0.490 | 0.490 |
| LogReg (TF-IDF char only) | 0.200 | 0.000 | - | - | 0.000 |
| LogReg (TF-IDF char only) | 0.300 | 0.000 | - | - | 0.000 |
| LogReg (TF-IDF char only) | 0.400 | 0.000 | - | - | 0.000 |
| LogReg (TF-IDF char only) | 0.500 | 0.000 | - | - | 0.000 |
| LogReg (TF-IDF char only) | 0.600 | 0.000 | - | - | 0.000 |
| LogReg (TF-IDF char only) | 0.700 | 0.000 | - | - | 0.000 |
| LogReg (TF-IDF char only) | 0.800 | 0.000 | - | - | 0.000 |
| LogReg (TF-IDF char only) | 0.900 | 0.000 | - | - | 0.000 |
| e5-small + LogReg | 0.000 | 1.000 | 0.531 | 0.469 | 0.469 |
| e5-small + LogReg | 0.200 | 0.000 | - | - | 0.000 |
| e5-small + LogReg | 0.300 | 0.000 | - | - | 0.000 |
| e5-small + LogReg | 0.400 | 0.000 | - | - | 0.000 |
| e5-small + LogReg | 0.500 | 0.000 | - | - | 0.000 |
| e5-small + LogReg | 0.600 | 0.000 | - | - | 0.000 |
| e5-small + LogReg | 0.700 | 0.000 | - | - | 0.000 |
| e5-small + LogReg | 0.800 | 0.000 | - | - | 0.000 |
| e5-small + LogReg | 0.900 | 0.000 | - | - | 0.000 |
| e5-base + LogReg | 0.000 | 1.000 | 0.531 | 0.469 | 0.469 |
| e5-base + LogReg | 0.200 | 0.833 | 0.581 | 0.419 | 0.349 |
| e5-base + LogReg | 0.300 | 0.396 | 0.750 | 0.250 | 0.099 |
| e5-base + LogReg | 0.400 | 0.161 | 0.839 | 0.161 | 0.026 |
| e5-base + LogReg | 0.500 | 0.057 | 1.000 | 0.000 | 0.000 |
| e5-base + LogReg | 0.600 | 0.010 | 1.000 | 0.000 | 0.000 |
| e5-base + LogReg | 0.700 | 0.000 | - | - | 0.000 |
| e5-base + LogReg | 0.800 | 0.000 | - | - | 0.000 |
| e5-base + LogReg | 0.900 | 0.000 | - | - | 0.000 |
| e5-small + kNN | 0.000 | 1.000 | 0.464 | 0.536 | 0.536 |
| e5-small + kNN | 0.200 | 1.000 | 0.464 | 0.536 | 0.536 |
| e5-small + kNN | 0.300 | 1.000 | 0.464 | 0.536 | 0.536 |
| e5-small + kNN | 0.400 | 1.000 | 0.464 | 0.536 | 0.536 |
| e5-small + kNN | 0.500 | 1.000 | 0.464 | 0.536 | 0.536 |
| e5-small + kNN | 0.600 | 1.000 | 0.464 | 0.536 | 0.536 |
| e5-small + kNN | 0.700 | 1.000 | 0.464 | 0.536 | 0.536 |
| e5-small + kNN | 0.800 | 1.000 | 0.464 | 0.536 | 0.536 |
| e5-small + kNN | 0.900 | 1.000 | 0.464 | 0.536 | 0.536 |
| e5-base + kNN | 0.000 | 1.000 | 0.500 | 0.500 | 0.500 |
| e5-base + kNN | 0.200 | 1.000 | 0.500 | 0.500 | 0.500 |
| e5-base + kNN | 0.300 | 1.000 | 0.500 | 0.500 | 0.500 |
| e5-base + kNN | 0.400 | 1.000 | 0.500 | 0.500 | 0.500 |
| e5-base + kNN | 0.500 | 1.000 | 0.500 | 0.500 | 0.500 |
| e5-base + kNN | 0.600 | 1.000 | 0.500 | 0.500 | 0.500 |
| e5-base + kNN | 0.700 | 1.000 | 0.500 | 0.500 | 0.500 |
| e5-base + kNN | 0.800 | 1.000 | 0.500 | 0.500 | 0.500 |
| e5-base + kNN | 0.900 | 1.000 | 0.500 | 0.500 | 0.500 |
| Agreement vote (2 of 3) | 0.000 | 1.000 | 0.536 | 0.464 | 0.464 |
| Agreement vote (2 of 3) | 0.200 | 1.000 | 0.536 | 0.464 | 0.464 |
| Agreement vote (2 of 3) | 0.300 | 1.000 | 0.536 | 0.464 | 0.464 |
| Agreement vote (2 of 3) | 0.400 | 0.964 | 0.551 | 0.449 | 0.432 |
| Agreement vote (2 of 3) | 0.500 | 0.964 | 0.551 | 0.449 | 0.432 |
| Agreement vote (2 of 3) | 0.600 | 0.964 | 0.551 | 0.449 | 0.432 |
| Agreement vote (2 of 3) | 0.700 | 0.641 | 0.642 | 0.358 | 0.229 |
| Agreement vote (2 of 3) | 0.800 | 0.641 | 0.642 | 0.358 | 0.229 |
| Agreement vote (2 of 3) | 0.900 | 0.641 | 0.642 | 0.358 | 0.229 |
