import os
import librosa
import numpy as np
from config import *

def get_label_from_path(path):
    for key in CLASS_MAPPING:
        if key in path:
            return CLASS_MAPPING[key]
    return None

def segment_audio(y, sr):
    segment_length = SEGMENT_DURATION * sr
    segments = []
    for i in range(0, len(y), segment_length):
        segment = y[i:i+segment_length]
        if len(segment) == segment_length:
            segments.append(segment)
    return segments

def load_data():
    X = []
    y = []

    for root, dirs, files in os.walk(DATASET_PATH):
        for file in files:
            if file.endswith(".wav"):
                filepath = os.path.join(root, file)
                label = get_label_from_path(filepath)

                if label is None:
                    continue

                audio, sr = librosa.load(filepath, sr=SAMPLE_RATE)
                segments = segment_audio(audio, sr)

                for segment in segments:
                    X.append(segment)
                    y.append(label)

    return np.array(X), np.array(y)