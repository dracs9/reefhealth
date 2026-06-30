import librosa
import numpy as np
from config import *

def extract_features(signal):
    mel = librosa.feature.melspectrogram(
        y=signal,
        sr=SAMPLE_RATE,
        n_mels=N_MELS
    )

    mel_db = librosa.power_to_db(mel, ref=np.max)

    mfcc = librosa.feature.mfcc(
        y=signal,
        sr=SAMPLE_RATE,
        n_mfcc=20
    )

    rms = librosa.feature.rms(y=signal).mean()
    centroid = librosa.feature.spectral_centroid(y=signal, sr=SAMPLE_RATE).mean()
    entropy = -np.sum(mel_db * np.log(np.abs(mel_db) + 1e-6))

    features = np.concatenate([
        mfcc.mean(axis=1),
        [rms, centroid, entropy]
    ])

    return mel_db, features