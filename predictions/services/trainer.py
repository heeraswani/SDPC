import warnings
from datetime import datetime

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, recall_score
from sklearn.model_selection import StratifiedKFold, cross_val_predict, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.base import clone

warnings.filterwarnings("ignore")


def build_candidate_models():
    candidates = {
        "logistic_regression": Pipeline(
            steps=[
                ("scaler", StandardScaler()),
                ("model", LogisticRegression(max_iter=1500, multi_class="auto")),
            ]
        ),
        "random_forest": RandomForestClassifier(
            n_estimators=250,
            random_state=42,
            n_jobs=-1,
            min_samples_split=2,
        ),
    }

    # Optional high-performance model if xgboost is installed.
    try:
        from xgboost import XGBClassifier

        candidates["xgboost"] = XGBClassifier(
            n_estimators=300,
            learning_rate=0.05,
            max_depth=5,
            subsample=0.9,
            colsample_bytree=0.9,
            objective="multi:softprob",
            num_class=3,
            eval_metric="mlogloss",
            random_state=42,
        )
    except Exception:
        pass

    return candidates


def _safe_branch_metrics(y_true, y_pred, branches):
    if branches is None:
        return {}
    out = {}
    branch_series = np.asarray(branches)
    y_true = np.asarray(y_true)
    y_pred = np.asarray(y_pred)
    for branch in sorted(set(branch_series.tolist())):
        mask = branch_series == branch
        if int(mask.sum()) == 0:
            continue
        b_true = y_true[mask]
        b_pred = y_pred[mask]
        out[str(branch)] = {
            "support": int(mask.sum()),
            "f1_weighted": round(float(f1_score(b_true, b_pred, average="weighted", zero_division=0)) * 100, 2),
            "high_recall": round(float(recall_score(b_true, b_pred, labels=[2], average="macro", zero_division=0)) * 100, 2),
        }
    return out


def train_and_select_best_model(X, y, branch_groups=None):
    if branch_groups is not None:
        X_train, X_test, y_train, y_test, _branch_train, branch_test = train_test_split(
            X, y, np.asarray(branch_groups), test_size=0.20, random_state=42, stratify=y
        )
    else:
        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=0.20, random_state=42, stratify=y
        )
        branch_test = None

    candidates = build_candidate_models()
    metrics = {}
    best_name = None
    best_model = None
    best_cv_f1 = -1.0
    best_cv_high_recall = -1.0
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)

    for model_name, model in candidates.items():
        # Cross-validation estimate on training split
        cv_pred = cross_val_predict(clone(model), X_train, y_train, cv=cv, method="predict")
        cv_f1 = float(f1_score(y_train, cv_pred, average="weighted", zero_division=0))
        cv_acc = float(accuracy_score(y_train, cv_pred))
        cv_high_recall = float(recall_score(y_train, cv_pred, labels=[2], average="macro", zero_division=0))

        model.fit(X_train, y_train)
        pred = model.predict(X_test)
        acc = float(accuracy_score(y_test, pred))
        f1 = float(f1_score(y_test, pred, average="weighted", zero_division=0))
        high_recall = float(recall_score(y_test, pred, labels=[2], average="macro", zero_division=0))
        metrics[model_name] = {
            "cv_accuracy": round(cv_acc * 100, 2),
            "cv_f1_weighted": round(cv_f1 * 100, 2),
            "cv_high_recall": round(cv_high_recall * 100, 2),
            "test_accuracy": round(acc * 100, 2),
            "test_f1_weighted": round(f1 * 100, 2),
            "test_high_recall": round(high_recall * 100, 2),
        }
        if branch_test is not None:
            metrics[model_name]["branch_metrics"] = _safe_branch_metrics(y_test, pred, branch_test)

        # Select by CV F1 first; break ties using HIGH-risk recall.
        if (cv_f1 > best_cv_f1) or (
            np.isclose(cv_f1, best_cv_f1) and cv_high_recall > best_cv_high_recall
        ):
            best_cv_f1 = cv_f1
            best_cv_high_recall = cv_high_recall
            best_name = model_name
            best_model = model

    if best_model is None:
        raise RuntimeError("No model could be trained successfully.")

    version_stamp = datetime.utcnow().strftime("%Y%m%d%H%M%S")
    model_version = f"{best_name}-v{version_stamp}"
    return best_name, model_version, best_model, metrics
