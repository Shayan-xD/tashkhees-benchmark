"""Agreement vote (round 2): three classifiers vote with their top class; the system
answers only when at least two agree, otherwise "not sure". Nothing is tuned.

The vote is stored like any classifier: "probabilities" are the vote shares (votes / 3),
so apply_threshold(share, VOTE_THRESHOLD) gives exactly the 2-of-3 rule. Without
abstention (for accuracy / macro F1) the forced label is the majority label, or, when all
three disagree, the argmax of the members' mean probability."""
import numpy as np

from .data import ABSTAIN

MIN_AGREE = 2
N_MEMBERS = 3
VOTE_THRESHOLD = MIN_AGREE / N_MEMBERS - 1e-9  # share >= 2/3


def agreement_vote(probas: list[np.ndarray], labels: list[str], min_agree: int = MIN_AGREE) -> dict:
    if len(probas) != N_MEMBERS:
        raise ValueError(f"agreement vote needs {N_MEMBERS} members, got {len(probas)}")
    shapes = {p.shape for p in probas}
    if len(shapes) != 1 or next(iter(shapes))[1] != len(labels):
        raise ValueError(f"member probability shapes differ or do not match the labels: {shapes}")
    n = probas[0].shape[0]
    votes = np.stack([p.argmax(1) for p in probas], axis=1)  # n x 3 class indices
    share = np.zeros((n, len(labels)))
    for j in range(N_MEMBERS):
        share[np.arange(n), votes[:, j]] += 1 / N_MEMBERS
    mean = np.mean(probas, axis=0)
    agree = np.rint(share.max(1) * N_MEMBERS).astype(int)
    forced_idx = np.where(agree >= min_agree, share.argmax(1), mean.argmax(1))
    forced = [labels[i] for i in forced_idx]
    final = [f if a >= min_agree else ABSTAIN for f, a in zip(forced, agree)]
    return {"share": share, "forced": forced, "final": final, "agree": agree.tolist(), "mean_proba": mean}
