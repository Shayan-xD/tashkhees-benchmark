**Accuracy (no abstention) and confidently-wrong rate (at the chosen threshold) by language. n per group: en=92, mixed=52, roman_urdu=48.**

| Classifier | Acc en | Acc mixed | Acc roman_urdu | CW en | CW mixed | CW roman_urdu |
|---|---|---|---|---|---|---|
| Majority class | 0.109 | 0.135 | 0.125 | 0.000 | 0.000 | 0.000 |
| Keyword rules | 0.750 | 0.712 | 0.729 | 0.174 | 0.231 | 0.208 |
| Naive Bayes | 0.435 | 0.404 | 0.396 | 0.217 | 0.269 | 0.229 |
| LogReg (TF-IDF) | 0.522 | 0.558 | 0.500 | 0.000 | 0.000 | 0.000 |
| Linear SVM (cal.) | 0.478 | 0.538 | 0.500 | 0.033 | 0.115 | 0.000 |
| Embeddings + LogReg | 0.598 | 0.500 | 0.438 | 0.000 | 0.000 | 0.000 |
