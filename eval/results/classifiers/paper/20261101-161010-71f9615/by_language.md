**Accuracy and macro F1 (no abstention; macro over the classes present in each group), coverage and CW/answered (rule 'CW/answered <= 5% (round 2)') by language. n per group: English=92, mixed=52, Roman Urdu=48.**

| Classifier | Acc English | Acc mixed | Acc Roman Urdu | F1 English | F1 mixed | F1 Roman Urdu | Cov. English | Cov. mixed | Cov. Roman Urdu | CW/ans. English | CW/ans. mixed | CW/ans. Roman Urdu |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Majority class | 0.109 | 0.135 | 0.125 | 0.022 | 0.026 | 0.025 | 1.000 | 1.000 | 1.000 | 0.891 | 0.865 | 0.875 |
| Keyword rules (author-informed) | 0.750 | 0.712 | 0.729 | 0.722 | 0.711 | 0.667 | 0.793 | 0.808 | 0.896 | 0.164 | 0.262 | 0.233 |
| Naive Bayes | 0.435 | 0.404 | 0.396 | 0.420 | 0.431 | 0.303 | 0.391 | 0.538 | 0.417 | 0.333 | 0.464 | 0.350 |
| LogReg (TF-IDF word+char) | 0.522 | 0.558 | 0.500 | 0.494 | 0.516 | 0.421 | 0.076 | 0.038 | 0.083 | 0.000 | 0.000 | 0.000 |
| Linear SVM (cal.) | 0.478 | 0.538 | 0.500 | 0.444 | 0.505 | 0.388 | 0.000 | 0.019 | 0.062 | - | 0.000 | 0.000 |
| LogReg (TF-IDF char only) | 0.511 | 0.538 | 0.479 | 0.473 | 0.486 | 0.411 | 1.000 | 1.000 | 1.000 | 0.489 | 0.462 | 0.521 |
| e5-small + LogReg | 0.598 | 0.500 | 0.438 | 0.531 | 0.465 | 0.357 | 0.000 | 0.000 | 0.000 | - | - | - |
| e5-base + LogReg | 0.576 | 0.500 | 0.479 | 0.531 | 0.471 | 0.398 | 0.011 | 0.019 | 0.000 | 0.000 | 0.000 | - |
| e5-small + kNN | 0.500 | 0.365 | 0.500 | 0.445 | 0.364 | 0.489 | 1.000 | 1.000 | 1.000 | 0.500 | 0.635 | 0.500 |
| e5-base + kNN | 0.533 | 0.462 | 0.479 | 0.515 | 0.474 | 0.402 | 1.000 | 1.000 | 1.000 | 0.467 | 0.538 | 0.521 |
| Agreement vote (2 of 3) | 0.522 | 0.558 | 0.542 | 0.487 | 0.518 | 0.437 | 0.957 | 1.000 | 0.938 | 0.455 | 0.442 | 0.444 |
