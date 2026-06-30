DATASET_PATH = "datasets/CoralSoundExplorer/audio/audio"

SAMPLE_RATE = 44100
SEGMENT_DURATION = 5  # seconds
N_MELS = 128

CLASS_MAPPING = {
    "naturel": 0,     # healthy
    "passe": 1,       # degraded
    "touriste": 2     # noisy
}

CLASS_NAMES = ["healthy", "degraded", "noisy"]