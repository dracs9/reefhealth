from src.data_loader import load_data
from src.features import extract_features
from src.model_rf import train_random_forest
import numpy as np
from tqdm import tqdm

print("Loading data...")
signals, labels = load_data()

print("Extracting features...")
feature_list = []

for signal in tqdm(signals):
    mel, features = extract_features(signal)
    feature_list.append(features)

X = np.array(feature_list)

print("Training Random Forest...")
model = train_random_forest(X, labels)