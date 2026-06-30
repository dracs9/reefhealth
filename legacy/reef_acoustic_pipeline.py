import os
from pathlib import Path
from dataclasses import dataclass
from typing import List, Tuple, Dict, Optional

import numpy as np
import librosa
from sklearn.preprocessing import LabelEncoder
from sklearn.model_selection import train_test_split, cross_val_score
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    precision_recall_fscore_support,
    confusion_matrix,
    classification_report,
)
import joblib
import matplotlib.pyplot as plt
import seaborn as sns

import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.utils.data import Dataset, DataLoader


###############################################################################
# Configuration
###############################################################################

PROJECT_ROOT = Path(__file__).resolve().parent
AUDIO_ROOT = PROJECT_ROOT / "datasets" / "CoralSoundExplorer" / "audio" / "audio"

CLASS_MAPPING = {
    "naturel": "healthy",
    "passe": "degraded",
    "touriste": "noisy",
}

SR = 44100
SEGMENT_DURATION = 5.0  # seconds
N_MELS = 128
N_MFCC = 20
N_FFT = 2048
HOP_LENGTH = 512


###############################################################################
# Data structures
###############################################################################

@dataclass
class FeatureSet:
    X: np.ndarray
    y: np.ndarray
    mel_spectrograms: List[np.ndarray]
    metadata: List[Dict]
    label_encoder: LabelEncoder
    feature_names: List[str]


@dataclass
class ModelArtifacts:
    model: RandomForestClassifier
    label_encoder: LabelEncoder
    feature_names: List[str]


###############################################################################
# Step 1 — Label mapping
###############################################################################

def get_label_from_path(filepath: Path) -> str:
    """
    Map a WAV file path to reef condition label using folder name.
    healthy  -> folders containing 'naturel'
    degraded -> folders containing 'passe'
    noisy    -> folders containing 'touriste'
    """
    # Example path:
    # .../audio/audio/2022_naturel_1/data_filtree/XXX.wav
    # condition_folder = '2022_naturel_1'
    condition_folder = filepath.parents[1].name  # go from wav -> data_filtree -> condition
    folder_lower = condition_folder.lower()
    for key, label in CLASS_MAPPING.items():
        if key in folder_lower:
            return label
    raise ValueError(f"Could not infer label from folder name: {condition_folder}")


###############################################################################
# Step 2 — Data preparation
###############################################################################

def find_wav_files(root: Path) -> List[Path]:
    """
    Recursively find all WAV files under `root` in any `data_filtree` subdir.
    """
    return sorted(root.glob("**/data_filtree/*.wav"))


def load_and_segment_audio(
    filepath: Path,
    sr: int = SR,
    segment_duration: float = SEGMENT_DURATION,
    normalize: bool = True,
) -> Tuple[List[np.ndarray], int]:
    """
    Load audio, resample to `sr` if needed, segment into non-overlapping
    windows of `segment_duration` seconds, and normalize amplitude per segment.
    """
    y, sr_loaded = librosa.load(str(filepath), sr=sr, mono=True)
    samples_per_segment = int(segment_duration * sr)

    total_segments = len(y) // samples_per_segment
    segments: List[np.ndarray] = []
    for i in range(total_segments):
        seg = y[i * samples_per_segment : (i + 1) * samples_per_segment]
        if normalize:
            max_amp = np.max(np.abs(seg))
            if max_amp > 0:
                seg = seg / max_amp
        segments.append(seg)

    return segments, sr


###############################################################################
# Step 3 — Feature extraction
###############################################################################

def spectral_entropy_from_spectrogram(S: np.ndarray) -> float:
    """
    Compute normalized spectral entropy from magnitude spectrogram S (freq x time).
    """
    power_spectrum = (S ** 2).sum(axis=1)  # sum over time -> freq distribution
    power_spectrum = np.maximum(power_spectrum, 1e-12)
    p = power_spectrum / power_spectrum.sum()
    entropy = -np.sum(p * np.log2(p))
    max_entropy = np.log2(len(p))
    return float(entropy / max_entropy)


def high_low_frequency_energy_ratios(
    S: np.ndarray, freqs: np.ndarray, low_cut: float = 0.0, mid_cut: float = 2000.0
) -> Tuple[float, float]:
    """
    Compute high-frequency (>= mid_cut) and low-frequency (< mid_cut) energy ratios.
    """
    power = S ** 2
    total_energy = power.sum()
    if total_energy <= 0:
        return 0.0, 0.0

    low_band = (freqs >= low_cut) & (freqs < mid_cut)
    high_band = freqs >= mid_cut

    low_energy = power[low_band].sum()
    high_energy = power[high_band].sum()

    low_ratio = float(low_energy / total_energy)
    high_ratio = float(high_energy / total_energy)
    return high_ratio, low_ratio


def extract_features_from_segment(
    segment: np.ndarray,
    sr: int,
) -> Tuple[np.ndarray, np.ndarray, float, float, float]:
    """
    Extract acoustic features from a single 5-second segment.

    Returns
    -------
    features: 1D array, ready for RandomForest
    mel_db:   2D mel spectrogram in dB (n_mels x time)
    high_ratio: high-frequency energy ratio (2–20 kHz)
    low_ratio:  low-frequency energy ratio (0–2 kHz)
    spec_entropy: normalized spectral entropy
    """
    # Mel spectrogram
    mel = librosa.feature.melspectrogram(
        y=segment,
        sr=sr,
        n_fft=N_FFT,
        hop_length=HOP_LENGTH,
        n_mels=N_MELS,
        power=2.0,
    )
    mel_db = librosa.power_to_db(mel, ref=np.max)
    mel_mean = mel_db.mean(axis=1)  # mean over time for each mel band

    # MFCCs from log-mel
    mfcc = librosa.feature.mfcc(S=mel_db, sr=sr, n_mfcc=N_MFCC)
    mfcc_mean = mfcc.mean(axis=1)

    # RMS energy
    rms = float(librosa.feature.rms(y=segment)[0].mean())

    # Spectral centroid
    centroid = float(librosa.feature.spectral_centroid(y=segment, sr=sr)[0].mean())

    # STFT for spectral entropy and band energy ratios
    S = np.abs(librosa.stft(segment, n_fft=N_FFT, hop_length=HOP_LENGTH))
    freqs = librosa.fft_frequencies(sr=sr, n_fft=N_FFT)

    spec_entropy = spectral_entropy_from_spectrogram(S)
    high_ratio, low_ratio = high_low_frequency_energy_ratios(
        S, freqs, low_cut=0.0, mid_cut=2000.0
    )

    # Combine into single feature vector
    feature_vector = np.concatenate(
        [
            mel_mean,  # 128
            mfcc_mean,  # 20
            np.array(
                [
                    rms,
                    centroid,
                    spec_entropy,
                    high_ratio,
                ]
            ),
        ]
    )

    return feature_vector, mel_db, high_ratio, low_ratio, spec_entropy


def build_feature_names() -> List[str]:
    names = [f"mel_mean_{i}" for i in range(N_MELS)]
    names += [f"mfcc_mean_{i+1}" for i in range(N_MFCC)]
    names += ["rms_mean", "spectral_centroid_mean", "spectral_entropy", "high_freq_ratio"]
    return names


def prepare_feature_set(audio_root: Path = AUDIO_ROOT) -> FeatureSet:
    """
    Walk the dataset, segment audio, extract features, and return FeatureSet.
    """
    wav_files = find_wav_files(audio_root)
    if not wav_files:
        raise FileNotFoundError(f"No WAV files found under {audio_root}")

    X_list: List[np.ndarray] = []
    y_list: List[str] = []
    mel_spectrograms: List[np.ndarray] = []
    metadata: List[Dict] = []

    feature_names = build_feature_names()

    for wav_path in wav_files:
        label = get_label_from_path(wav_path)
        segments, sr = load_and_segment_audio(wav_path)

        for idx, seg in enumerate(segments):
            feat_vec, mel_db, high_ratio, low_ratio, spec_entropy = extract_features_from_segment(
                seg, sr
            )
            X_list.append(feat_vec)
            y_list.append(label)
            mel_spectrograms.append(mel_db)
            metadata.append(
                {
                    "filepath": str(wav_path),
                    "segment_index": idx,
                    "high_freq_ratio": high_ratio,
                    "low_freq_ratio": low_ratio,
                    "spectral_entropy": spec_entropy,
                }
            )

    X = np.vstack(X_list)
    y = np.array(y_list)

    label_encoder = LabelEncoder()
    y_encoded = label_encoder.fit_transform(y)

    return FeatureSet(
        X=X,
        y=y_encoded,
        mel_spectrograms=mel_spectrograms,
        metadata=metadata,
        label_encoder=label_encoder,
        feature_names=feature_names,
    )


###############################################################################
# Step 4 — Models
###############################################################################

def train_random_forest(
    features: FeatureSet,
    test_size: float = 0.2,
    random_state: int = 42,
    n_estimators: int = 300,
    max_depth: Optional[int] = None,
    use_cross_val: bool = True,
) -> Tuple[ModelArtifacts, Dict]:
    """
    Train RandomForestClassifier on acoustic features.
    Returns model artifacts and evaluation metrics.
    """
    X_train, X_test, y_train, y_test = train_test_split(
        features.X,
        features.y,
        test_size=test_size,
        random_state=random_state,
        stratify=features.y,
    )

    clf = RandomForestClassifier(
        n_estimators=n_estimators,
        max_depth=max_depth,
        n_jobs=-1,
        random_state=random_state,
        class_weight="balanced",
    )

    if use_cross_val:
        cv_scores = cross_val_score(clf, features.X, features.y, cv=5, n_jobs=-1)
        print(f"Cross-validation accuracy (5-fold): {cv_scores.mean():.3f} ± {cv_scores.std():.3f}")

    clf.fit(X_train, y_train)

    y_pred = clf.predict(X_test)
    y_prob = clf.predict_proba(X_test)

    acc = accuracy_score(y_test, y_pred)
    precision, recall, f1, _ = precision_recall_fscore_support(
        y_test, y_pred, average="weighted", zero_division=0
    )
    cm = confusion_matrix(y_test, y_pred)

    print("\nClassification report:")
    target_names = features.label_encoder.inverse_transform(
        np.sort(np.unique(features.y))
    )
    print(
        classification_report(
            y_test, y_pred, target_names=target_names, zero_division=0
        )
    )

    metrics = {
        "accuracy": acc,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "confusion_matrix": cm,
        "y_test": y_test,
        "y_pred": y_pred,
        "y_prob": y_prob,
    }

    artifacts = ModelArtifacts(
        model=clf,
        label_encoder=features.label_encoder,
        feature_names=features.feature_names,
    )

    return artifacts, metrics


###############################################################################
# Simple CNN model for Option B (on Mel-spectrograms)
###############################################################################

class MelSpectrogramDataset(Dataset):
    def __init__(self, mels: List[np.ndarray], labels: np.ndarray):
        # Pad / truncate mel spectrograms to common time dimension
        max_time = max(mel.shape[1] for mel in mels)
        self.data = []
        for mel in mels:
            if mel.shape[1] < max_time:
                pad_width = max_time - mel.shape[1]
                mel_padded = np.pad(mel, ((0, 0), (0, pad_width)), mode="constant")
            else:
                mel_padded = mel[:, :max_time]
            # Add channel dimension (1, n_mels, time)
            self.data.append(mel_padded[np.newaxis, :, :].astype(np.float32))
        self.data = np.stack(self.data)
        self.labels = labels.astype(np.int64)

    def __len__(self) -> int:
        return len(self.labels)

    def __getitem__(self, idx: int):
        return self.data[idx], self.labels[idx]


class SimpleCNN(nn.Module):
    def __init__(self, n_classes: int):
        super().__init__()
        self.conv1 = nn.Conv2d(1, 16, kernel_size=3, padding=1)
        self.conv2 = nn.Conv2d(16, 32, kernel_size=3, padding=1)
        self.pool = nn.MaxPool2d(2, 2)
        self.dropout = nn.Dropout(0.3)
        self.fc1 = nn.Linear(32 * (N_MELS // 4) * (64 // 4), 128)
        self.fc2 = nn.Linear(128, n_classes)

    def forward(self, x):
        x = self.pool(F.relu(self.conv1(x)))
        x = self.pool(F.relu(self.conv2(x)))
        x = self.dropout(x)
        x = torch.flatten(x, 1)
        x = F.relu(self.fc1(x))
        x = self.dropout(x)
        x = self.fc2(x)
        return x


###############################################################################
# Step 5 — Evaluation and plots
###############################################################################

def plot_confusion_matrix(cm: np.ndarray, class_names: List[str], title: str = "Confusion matrix"):
    plt.figure(figsize=(6, 5))
    sns.heatmap(
        cm,
        annot=True,
        fmt="d",
        cmap="Blues",
        xticklabels=class_names,
        yticklabels=class_names,
    )
    plt.xlabel("Predicted label")
    plt.ylabel("True label")
    plt.title(title)
    plt.tight_layout()
    plt.show()


def plot_feature_importance(artifacts: ModelArtifacts, top_k: int = 20):
    importances = artifacts.model.feature_importances_
    indices = np.argsort(importances)[::-1][:top_k]
    names = [artifacts.feature_names[i] for i in indices]
    vals = importances[indices]

    plt.figure(figsize=(8, 5))
    sns.barplot(x=vals, y=names, orient="h")
    plt.xlabel("Importance")
    plt.ylabel("Feature")
    plt.title(f"Top {top_k} RandomForest feature importances")
    plt.tight_layout()
    plt.show()


###############################################################################
# Step 6 — Health score
###############################################################################

def compute_health_score(
    high_freq_ratios: List[float],
    low_freq_ratios: List[float],
    spectral_entropies: List[float],
    w1: float = 0.5,
    w2: float = 0.3,
    w3: float = 0.2,
) -> float:
    """
    Compute reef health score in [0, 100].

    AcousticComplexity  ~ 1 - mean spectral entropy
    HighFrequencyEnergy ~ mean high-frequency energy ratio (2–20 kHz)
    LowFrequencyNoise   ~ mean low-frequency energy ratio (0–2 kHz), inverted
    """
    if len(high_freq_ratios) == 0:
        return 0.0

    acoustic_complexity = 1.0 - float(np.mean(spectral_entropies))
    acoustic_complexity = np.clip(acoustic_complexity, 0.0, 1.0)

    high_energy = float(np.mean(high_freq_ratios))
    high_energy = np.clip(high_energy, 0.0, 1.0)

    low_energy = float(np.mean(low_freq_ratios))
    low_energy = np.clip(low_energy, 0.0, 1.0)
    low_frequency_noise = 1.0 - low_energy  # more low freq energy -> more noise

    raw_score = w1 * acoustic_complexity + w2 * high_energy + w3 * low_frequency_noise
    raw_score = np.clip(raw_score, 0.0, 1.0)

    return float(raw_score * 100.0)


###############################################################################
# Step 7 — Real-time prediction function
###############################################################################

def predict_file(
    filepath: str,
    artifacts: ModelArtifacts,
    sr: int = SR,
    segment_duration: float = SEGMENT_DURATION,
) -> Tuple[str, np.ndarray, float]:
    """
    Load a WAV file, extract features, predict class probabilities, and
    compute a health score.

    Returns
    -------
    predicted_label: str
    probabilities:   np.ndarray of shape (n_classes,)
    health_score:    float in [0, 100]
    """
    path = Path(filepath)
    if not path.exists():
        raise FileNotFoundError(path)

    segments, sr_loaded = load_and_segment_audio(path, sr=sr, segment_duration=segment_duration)
    if not segments:
        raise ValueError("Audio is shorter than one segment; increase duration or use longer file.")

    feature_vectors: List[np.ndarray] = []
    high_ratios: List[float] = []
    low_ratios: List[float] = []
    entropies: List[float] = []

    for seg in segments:
        feat_vec, _mel_db, high_ratio, low_ratio, spec_entropy = extract_features_from_segment(
            seg, sr_loaded
        )
        feature_vectors.append(feat_vec)
        high_ratios.append(high_ratio)
        low_ratios.append(low_ratio)
        entropies.append(spec_entropy)

    X_seg = np.vstack(feature_vectors)
    probs_seg = artifacts.model.predict_proba(X_seg)
    mean_probs = probs_seg.mean(axis=0)
    pred_idx = int(np.argmax(mean_probs))
    predicted_label = artifacts.label_encoder.inverse_transform([pred_idx])[0]

    health_score = compute_health_score(high_ratios, low_ratios, entropies)

    print(f"File: {filepath}")
    print(f"Predicted reef condition: {predicted_label}")
    print("Class probabilities:")
    for idx, p in enumerate(mean_probs):
        cls_name = artifacts.label_encoder.inverse_transform([idx])[0]
        print(f"  {cls_name:>8}: {p:.3f}")
    print(f"Health score: {health_score:.1f} / 100")

    return predicted_label, mean_probs, health_score


###############################################################################
# Utility functions for saving/loading models and features
###############################################################################

def save_model_artifacts(artifacts: ModelArtifacts, path: Path):
    path = Path(path)
    joblib.dump(
        {
            "model": artifacts.model,
            "label_encoder": artifacts.label_encoder,
            "feature_names": artifacts.feature_names,
        },
        path,
    )
    print(f"Saved model artifacts to {path}")


def load_model_artifacts(path: Path) -> ModelArtifacts:
    obj = joblib.load(path)
    return ModelArtifacts(
        model=obj["model"],
        label_encoder=obj["label_encoder"],
        feature_names=obj["feature_names"],
    )


def save_features(feature_set: FeatureSet, path: Path):
    path = Path(path)
    np.savez_compressed(
        path,
        X=feature_set.X,
        y=feature_set.y,
        feature_names=np.array(feature_set.feature_names),
        labels_raw=feature_set.label_encoder.inverse_transform(feature_set.y),
    )
    print(f"Saved features to {path}")


###############################################################################
# Main script entry point
###############################################################################

def main():
    print("Preparing dataset and extracting features...")
    features = prepare_feature_set(AUDIO_ROOT)
    print(f"Total segments: {features.X.shape[0]}")
    print(f"Feature dimension: {features.X.shape[1]}")

    print("\nTraining RandomForest classifier...")
    artifacts, metrics = train_random_forest(features)
    print(
        f"\nTest accuracy: {metrics['accuracy']:.3f}, "
        f"precision: {metrics['precision']:.3f}, "
        f"recall: {metrics['recall']:.3f}, "
        f"F1-score: {metrics['f1']:.3f}"
    )

    class_indices = np.sort(np.unique(features.y))
    class_names = features.label_encoder.inverse_transform(class_indices)
    plot_confusion_matrix(metrics["confusion_matrix"], list(class_names))
    plot_feature_importance(artifacts, top_k=20)

    # Example: save artifacts and features
    save_model_artifacts(artifacts, PROJECT_ROOT / "reef_rf_model.joblib")
    save_features(features, PROJECT_ROOT / "reef_features_rf.npz")

    # Example: run prediction on first WAV file
    wav_files = find_wav_files(AUDIO_ROOT)
    if wav_files:
        example_file = wav_files[0]
        print("\nRunning predict_file() on example file:")
        predict_file(str(example_file), artifacts)


if __name__ == "__main__":
    main()

