"""The classifiers (round 1: six; round 2 adds char-only TF-IDF, a larger embedding model and
nearest-neighbour heads; the agreement vote is in vote.py). Each spec builds a model with fit(texts, labels, groups) and
predict_proba(texts) whose columns follow data.LABELS (classes missing from a training
fold get probability 0). Parameter grids are searched by grouped CV on train only."""
from dataclasses import dataclass, field
from typing import Callable

import numpy as np
from sklearn.calibration import CalibratedClassifierCV
from sklearn.dummy import DummyClassifier
from sklearn.feature_extraction.text import CountVectorizer, TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.naive_bayes import MultinomialNB
from sklearn.neighbors import KNeighborsClassifier
from sklearn.pipeline import FeatureUnion, make_pipeline
from sklearn.svm import LinearSVC

from .data import LABELS
from .keywords import KeywordClassifier

SEED = 0
EMBEDDING_MODEL = "intfloat/multilingual-e5-small"
EMBEDDING_MODEL_BASE = "intfloat/multilingual-e5-base"  # round 2: same family, ~2.4x the parameters
EMBEDDING_MODELS = {"e5_small": EMBEDDING_MODEL, "e5_base": EMBEDDING_MODEL_BASE}
E5_PREFIX = "query: "  # e5 models expect this prefix for single-text classification inputs


def tfidf_word_char():
    return FeatureUnion([
        ("word", TfidfVectorizer(analyzer="word", ngram_range=(1, 2), sublinear_tf=True, lowercase=True)),
        ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True, lowercase=True)),
    ])


def _align(proba: np.ndarray, classes) -> np.ndarray:
    out = np.zeros((proba.shape[0], len(LABELS)))
    for j, c in enumerate(classes):
        out[:, LABELS.index(c)] = proba[:, j]
    return out


class SklearnText:
    """Wraps an sklearn estimator that takes raw texts (a pipeline)."""

    def __init__(self, build: Callable[[list[str]], object]):
        self._build = build  # groups -> estimator (SVM calibration needs the groups)

    def fit(self, texts, labels, groups=None):
        self.est = self._build(groups)
        self.est.fit(list(texts), list(labels))
        return self

    def predict_proba(self, texts) -> np.ndarray:
        return _align(self.est.predict_proba(list(texts)), self.est.classes_)


class KeywordModel:
    def fit(self, texts, labels, groups=None):
        self.kw = KeywordClassifier().fit(texts)
        return self

    def predict_proba(self, texts) -> np.ndarray:
        return self.kw.predict_proba(list(texts))


class Encoder:
    """Sentence-transformers encoder with an in-memory cache (CV re-uses embeddings)."""

    def __init__(self, name: str = EMBEDDING_MODEL):
        from sentence_transformers import SentenceTransformer
        import torch
        torch.manual_seed(SEED)
        self.name = name
        self.model = SentenceTransformer(name, device="cpu")
        self.cache: dict[str, np.ndarray] = {}

    def encode(self, texts, use_cache: bool = True) -> np.ndarray:
        texts = list(texts)
        todo = [t for t in dict.fromkeys(texts) if not (use_cache and t in self.cache)]
        if todo:
            vecs = self.model.encode([E5_PREFIX + t for t in todo], batch_size=32, normalize_embeddings=True,
                                     show_progress_bar=False, convert_to_numpy=True)
            fresh = dict(zip(todo, vecs))
            if use_cache:
                self.cache.update(fresh)
        else:
            fresh = {}
        return np.vstack([fresh[t] if t in fresh else self.cache[t] for t in texts])


class EmbeddingHead:
    """A frozen encoder plus a small scikit-learn head trained on its embeddings."""

    def __init__(self, encoder: Encoder, make_head: Callable[[], object]):
        self.encoder, self._make_head = encoder, make_head
        self.use_cache = True

    def fit(self, texts, labels, groups=None):
        X = self.encoder.encode(texts, self.use_cache)
        self.head = self._make_head()
        self.head.fit(X, list(labels))
        return self

    def predict_proba(self, texts) -> np.ndarray:
        return _align(self.head.predict_proba(self.encoder.encode(texts, self.use_cache)), self.head.classes_)


def EmbeddingLR(encoder: Encoder, C: float, class_weight) -> EmbeddingHead:
    return EmbeddingHead(encoder, lambda: LogisticRegression(C=C, class_weight=class_weight, max_iter=5000,
                                                             random_state=SEED))


def EmbeddingKNN(encoder: Encoder, k: int, weights: str) -> EmbeddingHead:
    """k nearest training tickets by cosine similarity (embeddings are L2-normalised).
    Probability of a class = (weighted) share of the k neighbours with that label."""
    return EmbeddingHead(encoder, lambda: KNeighborsClassifier(n_neighbors=k, weights=weights, metric="cosine",
                                                               algorithm="brute"))


def _calibrated_svm(C: float):
    # Sigmoid calibration with sklearn's default 3-fold (stratified by row) inner CV.
    # A scenario-grouped inner CV was tried first (ensemble=True and ensemble=False): with only
    # 1-3 scenarios per class, inner folds miss whole classes and the calibrated probabilities
    # broke (train OOF macro F1 0.14 vs 0.31, worse log-loss). Chosen on train CV only; see
    # docs/EVALUATION.md, "Ticket-classifier benchmark", "Notes for the paper".
    def build(groups):
        return make_pipeline(tfidf_word_char(), CalibratedClassifierCV(
            LinearSVC(C=C, random_state=SEED, max_iter=20000), method="sigmoid", cv=3))
    return build


@dataclass
class Spec:
    name: str
    title: str
    make: Callable[[dict], object]
    grid: list[dict] = field(default_factory=lambda: [{}])
    learns: bool = True
    encoder_key: str | None = None  # "e5_small" / "e5_base" for embedding classifiers


def tfidf_char(ngram_range: tuple[int, int]):
    return TfidfVectorizer(analyzer="char_wb", ngram_range=tuple(ngram_range), sublinear_tf=True, lowercase=True)


EMBEDDING_SPECS = ("embeddings_logreg", "embeddings_base_logreg", "knn_e5_small", "knn_e5_base")


def specs(encoder_factory: Callable[[], Encoder] | None = None,
          encoders: dict[str, Callable[[], Encoder]] | None = None) -> list[Spec]:
    """encoders: {"e5_small": factory, "e5_base": factory}; encoder_factory is the round-1
    shorthand for {"e5_small": encoder_factory}. Embedding specs appear only for given encoders."""
    grid = lambda **kw: [dict(zip(kw, v)) for v in __import__("itertools").product(*kw.values())]  # noqa: E731
    out = [
        Spec("majority", "Majority class",
             lambda p: SklearnText(lambda g: DummyClassifier(strategy="prior"))),
        Spec("keyword_rules", "Keyword rules (author-informed)", lambda p: KeywordModel(), learns=False),
        Spec("naive_bayes", "Multinomial Naive Bayes",
             lambda p: SklearnText(lambda g: make_pipeline(
                 (TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True) if p["features"] == "tfidf"
                  else CountVectorizer(ngram_range=(1, 2))), MultinomialNB(alpha=p["alpha"]))),
             grid(features=["counts", "tfidf"], alpha=[0.01, 0.03, 0.1, 0.3, 1.0])),
        Spec("logreg_tfidf", "Logistic regression, TF-IDF word+char",
             lambda p: SklearnText(lambda g: make_pipeline(tfidf_word_char(), LogisticRegression(
                 C=p["C"], class_weight=p["class_weight"], max_iter=5000, random_state=SEED))),
             grid(C=[0.03, 0.1, 0.3, 1, 3, 10, 30], class_weight=[None, "balanced"])),
        Spec("linear_svm_calibrated", "Linear SVM, TF-IDF word+char, sigmoid-calibrated",
             lambda p: SklearnText(_calibrated_svm(p["C"])),
             grid(C=[0.01, 0.03, 0.1, 0.3, 1, 3])),
        Spec("logreg_char", "Logistic regression, TF-IDF char n-grams only",
             lambda p: SklearnText(lambda g: make_pipeline(tfidf_char(p["ngram_range"]), LogisticRegression(
                 C=p["C"], class_weight=p["class_weight"], max_iter=5000, random_state=SEED))),
             grid(ngram_range=[(1, 4), (2, 5), (3, 6)], C=[0.03, 0.1, 0.3, 1, 3, 10, 30],
                  class_weight=[None, "balanced"])),
    ]
    encoders = dict(encoders or {})
    if encoder_factory is not None:
        encoders.setdefault("e5_small", encoder_factory)
    holders: dict[str, Encoder] = {}

    def enc(key):
        if key not in holders:
            holders[key] = encoders[key]()
        return holders[key]

    lr_grid = grid(C=[0.3, 1, 3, 10, 30, 100], class_weight=[None, "balanced"])
    knn_grid = grid(k=[1, 3, 5, 7, 9, 15, 25], weights=["uniform", "distance"])
    if "e5_small" in encoders:
        out.append(Spec("embeddings_logreg", f"Multilingual embeddings ({EMBEDDING_MODEL}) + logistic regression",
                        lambda p: EmbeddingLR(enc("e5_small"), p["C"], p["class_weight"]), lr_grid,
                        encoder_key="e5_small"))
    if "e5_base" in encoders:
        out.append(Spec("embeddings_base_logreg",
                        f"Multilingual embeddings ({EMBEDDING_MODEL_BASE}) + logistic regression",
                        lambda p: EmbeddingLR(enc("e5_base"), p["C"], p["class_weight"]), lr_grid,
                        encoder_key="e5_base"))
    if "e5_small" in encoders:
        out.append(Spec("knn_e5_small", f"k nearest neighbours, cosine, on {EMBEDDING_MODEL}",
                        lambda p: EmbeddingKNN(enc("e5_small"), p["k"], p["weights"]), knn_grid,
                        encoder_key="e5_small"))
    if "e5_base" in encoders:
        out.append(Spec("knn_e5_base", f"k nearest neighbours, cosine, on {EMBEDDING_MODEL_BASE}",
                        lambda p: EmbeddingKNN(enc("e5_base"), p["k"], p["weights"]), knn_grid,
                        encoder_key="e5_base"))
    return out
