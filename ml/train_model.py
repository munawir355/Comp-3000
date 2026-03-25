"""
Train phishing detection model on the dataset.
Run this script once before starting the application.
"""
import os
import sys
import re
import joblib
import pandas as pd
import numpy as np
from sklearn.pipeline import Pipeline
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split, cross_val_score
from sklearn.metrics import classification_report, accuracy_score
from sklearn.preprocessing import LabelEncoder

DATASET_PATH = r'C:\Users\Naveed PC\Desktop\Senior Projects All\UK Project\SME\phishing_email_dataset_v2.csv'
MODEL_PATH = os.path.join(os.path.dirname(__file__), 'phishing_model.pkl')


def clean_text(text):
    if not isinstance(text, str):
        return ''
    text = text.lower()
    text = re.sub(r'http\S+|www\S+', ' urltoken ', text)
    text = re.sub(r'\S+@\S+', ' emailtoken ', text)
    text = re.sub(r'[^a-z0-9\s]', ' ', text)
    text = re.sub(r'\s+', ' ', text).strip()
    return text


def extract_features_text(df):
    """Combine subject and body into single text field."""
    subject_col = None
    body_col = None
    label_col = None

    col_lower = {c.lower(): c for c in df.columns}

    for candidate in ['subject', 'email_subject', 'Subject']:
        if candidate.lower() in col_lower:
            subject_col = col_lower[candidate.lower()]
            break

    for candidate in ['body', 'email_body', 'Body', 'text', 'content', 'message']:
        if candidate.lower() in col_lower:
            body_col = col_lower[candidate.lower()]
            break

    for candidate in ['label', 'is_phishing', 'phishing', 'class', 'target', 'spam']:
        if candidate.lower() in col_lower:
            label_col = col_lower[candidate.lower()]
            break

    if label_col is None:
        raise ValueError(f"Could not find label column. Available columns: {list(df.columns)}")

    texts = []
    for _, row in df.iterrows():
        parts = []
        if subject_col:
            parts.append(str(row.get(subject_col, '')))
        if body_col:
            parts.append(str(row.get(body_col, '')))
        if not parts:
            # use all non-label columns
            for col in df.columns:
                if col != label_col:
                    parts.append(str(row[col]))
        texts.append(clean_text(' '.join(parts)))

    return texts, label_col


def load_labels(df, label_col):
    labels = df[label_col].copy()
    # Normalize to 0/1
    unique_vals = labels.unique()
    if set(str(v).lower() for v in unique_vals).issubset({'0', '1', 'true', 'false'}):
        labels = labels.apply(lambda x: 1 if str(x).lower() in ('1', 'true') else 0)
    elif set(str(v).lower() for v in unique_vals).issubset({'phishing', 'legitimate', 'ham', 'spam', 'safe'}):
        labels = labels.apply(lambda x: 1 if str(x).lower() in ('phishing', 'spam') else 0)
    else:
        le = LabelEncoder()
        labels = le.fit_transform(labels.astype(str))
    return labels.values if hasattr(labels, 'values') else np.array(labels)


def train():
    print(f"Loading dataset from: {DATASET_PATH}")
    try:
        df = pd.read_csv(DATASET_PATH, encoding='utf-8', low_memory=False)
    except UnicodeDecodeError:
        df = pd.read_csv(DATASET_PATH, encoding='latin-1', low_memory=False)

    print(f"Dataset shape: {df.shape}")
    print(f"Columns: {list(df.columns)}")

    df = df.dropna(how='all')

    texts, label_col = extract_features_text(df)
    labels = load_labels(df, label_col)

    print(f"Label distribution: {np.bincount(labels)}")
    print(f"Total samples: {len(texts)}")

    X_train, X_test, y_train, y_test = train_test_split(
        texts, labels, test_size=0.2, random_state=42, stratify=labels
    )

    # Try both models
    rf_pipeline = Pipeline([
        ('tfidf', TfidfVectorizer(
            max_features=10000,
            ngram_range=(1, 2),
            sublinear_tf=True,
            min_df=2,
            stop_words='english'
        )),
        ('clf', RandomForestClassifier(n_estimators=100, random_state=42, n_jobs=-1))
    ])

    lr_pipeline = Pipeline([
        ('tfidf', TfidfVectorizer(
            max_features=10000,
            ngram_range=(1, 2),
            sublinear_tf=True,
            min_df=2,
            stop_words='english'
        )),
        ('clf', LogisticRegression(max_iter=1000, random_state=42, C=1.0))
    ])

    print("\nTraining RandomForest...")
    rf_pipeline.fit(X_train, y_train)
    rf_score = accuracy_score(y_test, rf_pipeline.predict(X_test))
    print(f"RandomForest Test Accuracy: {rf_score:.4f}")
    print(classification_report(y_test, rf_pipeline.predict(X_test)))

    print("\nTraining LogisticRegression...")
    lr_pipeline.fit(X_train, y_train)
    lr_score = accuracy_score(y_test, lr_pipeline.predict(X_test))
    print(f"LogisticRegression Test Accuracy: {lr_score:.4f}")
    print(classification_report(y_test, lr_pipeline.predict(X_test)))

    best_model = rf_pipeline if rf_score >= lr_score else lr_pipeline
    best_name = "RandomForest" if rf_score >= lr_score else "LogisticRegression"
    best_score = max(rf_score, lr_score)

    print(f"\nBest model: {best_name} with accuracy {best_score:.4f}")
    print(f"Saving model to: {MODEL_PATH}")

    joblib.dump(best_model, MODEL_PATH)
    print("Model saved successfully!")
    return best_model


def load_model():
    if not os.path.exists(MODEL_PATH):
        print("Model not found, training now...")
        return train()
    return joblib.load(MODEL_PATH)


def predict(model, sender, subject, body):
    text = clean_text(f"{subject} {body} {sender}")
    prediction = model.predict([text])[0]
    confidence = float(model.predict_proba([text])[0][prediction])
    return int(prediction), confidence


if __name__ == '__main__':
    train()
