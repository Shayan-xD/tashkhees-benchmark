**Test results under both abstain rules; thresholds chosen on out-of-fold train predictions only. '5% reached on CV': whether any threshold met CW/answered <= 5% out-of-fold (else the highest-precision threshold is used). The agreement vote has one fixed rule (2 of 3 agree).**

| Classifier | Abstain rule | Threshold | 5% reached on CV | Coverage | Acc (answered) | CW/answered | CW/all |
|---|---|---|---|---|---|---|---|
| Majority class | CW/answered <= 5% (round 2) | 0.000 | no | 1.000 | 0.120 | 0.880 | 0.880 |
| Majority class | max utility +1/0/-2 (round 1) | 0.250 | - | 0.000 | - | - | 0.000 |
| Keyword rules (author-informed) | CW/answered <= 5% (round 2) | 0.670 | no | 0.823 | 0.791 | 0.209 | 0.172 |
| Keyword rules (author-informed) | max utility +1/0/-2 (round 1) | 0.650 | - | 0.891 | 0.778 | 0.222 | 0.198 |
| Naive Bayes | CW/answered <= 5% (round 2) | 0.990 | no | 0.438 | 0.619 | 0.381 | 0.167 |
| Naive Bayes | max utility +1/0/-2 (round 1) | 0.950 | - | 0.547 | 0.571 | 0.429 | 0.234 |
| LogReg (TF-IDF word+char) | CW/answered <= 5% (round 2) | 0.190 | no | 0.068 | 1.000 | 0.000 | 0.000 |
| LogReg (TF-IDF word+char) | max utility +1/0/-2 (round 1) | 0.250 | - | 0.000 | - | - | 0.000 |
| Linear SVM (cal.) | CW/answered <= 5% (round 2) | 0.900 | yes | 0.021 | 1.000 | 0.000 | 0.000 |
| Linear SVM (cal.) | max utility +1/0/-2 (round 1) | 0.800 | - | 0.151 | 0.690 | 0.310 | 0.047 |
| LogReg (TF-IDF char only) | CW/answered <= 5% (round 2) | 0.000 | no | 1.000 | 0.510 | 0.490 | 0.490 |
| LogReg (TF-IDF char only) | max utility +1/0/-2 (round 1) | 0.150 | - | 0.000 | - | - | 0.000 |
| e5-small + LogReg | CW/answered <= 5% (round 2) | 0.180 | yes | 0.000 | - | - | 0.000 |
| e5-small + LogReg | max utility +1/0/-2 (round 1) | 0.200 | - | 0.000 | - | - | 0.000 |
| e5-base + LogReg | CW/answered <= 5% (round 2) | 0.620 | yes | 0.010 | 1.000 | 0.000 | 0.000 |
| e5-base + LogReg | max utility +1/0/-2 (round 1) | 0.350 | - | 0.245 | 0.787 | 0.213 | 0.052 |
| e5-small + kNN | CW/answered <= 5% (round 2) | 0.000 | no | 1.000 | 0.464 | 0.536 | 0.536 |
| e5-small + kNN | max utility +1/0/-2 (round 1) | 0.000 | - | 1.000 | 0.464 | 0.536 | 0.536 |
| e5-base + kNN | CW/answered <= 5% (round 2) | 0.000 | no | 1.000 | 0.500 | 0.500 | 0.500 |
| e5-base + kNN | max utility +1/0/-2 (round 1) | 0.000 | - | 1.000 | 0.500 | 0.500 | 0.500 |
| Agreement vote (2 of 3) | CW/answered <= 5% (round 2) | 0.667 | - | 0.964 | 0.551 | 0.449 | 0.432 |
| Agreement vote (2 of 3) | max utility +1/0/-2 (round 1) | 0.667 | - | 0.964 | 0.551 | 0.449 | 0.432 |
