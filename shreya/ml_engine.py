
import os
import joblib
import pandas as pd

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR = os.path.join(BASE_DIR, "models")


def load_saved_model(filename):
    path = os.path.join(MODEL_DIR, filename)

    if not os.path.exists(path):
        raise FileNotFoundError(
            f"{filename} not found. Run python train_models.py first."
        )

    return joblib.load(path)


def prepare_input(data):
    row = dict(data)

    if "date" in row:
        dt = pd.to_datetime(row["date"], errors="coerce")
    elif "record_date" in row:
        dt = pd.to_datetime(row["record_date"], errors="coerce")
    else:
        dt = pd.NaT

    row["month"] = 0 if pd.isna(dt) else dt.month
    row["day_of_year"] = 0 if pd.isna(dt) else dt.dayofyear

    row.setdefault("recycled_kg", 0)
    row.setdefault("emission_factor", 0)
    row.setdefault("quantity_kg", 0)
    row.setdefault("waste_type", "Other")
    row.setdefault("location", "Unknown")

    return row


def predict_waste(data):
    saved = load_saved_model("waste_model.pkl")
    row = prepare_input(data)

    X = pd.DataFrame([row])[saved["features"]]
    prediction = saved["model"].predict(X)[0]

    return round(max(0, float(prediction)), 2)


def predict_carbon(data):
    saved = load_saved_model("carbon_model.pkl")
    row = prepare_input(data)

    X = pd.DataFrame([row])[saved["features"]]
    prediction = saved["model"].predict(X)[0]

    return round(max(0, float(prediction)), 4)


def detect_anomaly(data):
    saved = load_saved_model("anomaly_model.pkl")
    row = prepare_input(data)

    for column in saved["features"]:
        row.setdefault(column, 0)

    X = pd.DataFrame([row])[saved["features"]]
    X = X.apply(pd.to_numeric, errors="coerce").fillna(0)

    result = int(saved["model"].predict(X)[0])

    return {
        "status": "Unusual" if result == -1 else "Normal",
        "anomaly_value": result
    }


def predict_recycled(data):
    """Predict recycled waste (kg) from category, quantity, date and location."""
    saved = load_saved_model("recycled_model.pkl")
    row = prepare_input(data)
    X = pd.DataFrame([row])[saved["features"]]
    prediction = saved["model"].predict(X)[0]
    return round(max(0.0, float(prediction)), 2)
