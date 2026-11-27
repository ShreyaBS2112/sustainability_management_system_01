"""Train the three SmartWasteCarbon models from the supplied 50,000-row Excel dataset."""
import os
import joblib
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import OneHotEncoder
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.linear_model import LinearRegression
from sklearn.ensemble import RandomForestRegressor, IsolationForest
from sklearn.metrics import mean_absolute_error, r2_score

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
EXCEL_FILE = os.path.join(DATA_DIR, "SmartWasteCarbon_50000_dataset.xlsx")
CSV_FILE = os.path.join(DATA_DIR, "SmartWasteCarbon_training_dataset.csv")
MODEL_DIR = os.path.join(BASE_DIR, "models")
os.makedirs(MODEL_DIR, exist_ok=True)


def load_dataset():
    print("\nLoading the project training dataset...")
    if os.path.exists(EXCEL_FILE):
        df = pd.read_excel(EXCEL_FILE)
        source = os.path.basename(EXCEL_FILE)
    elif os.path.exists(CSV_FILE):
        df = pd.read_csv(CSV_FILE)
        source = os.path.basename(CSV_FILE)
    else:
        raise FileNotFoundError("Place SmartWasteCarbon_50000_dataset.xlsx inside the data folder.")

    required = ["record_date", "waste_type", "location", "quantity_kg", "recycled_kg", "emission_factor", "carbon_emission_kg"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"Dataset is missing columns: {missing}")
    df["record_date"] = pd.to_datetime(df["record_date"], errors="coerce")
    for col in ["quantity_kg", "recycled_kg", "emission_factor", "carbon_emission_kg"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna(subset=required).copy()
    df = df[(df.quantity_kg > 0) & (df.recycled_kg >= 0) & (df.recycled_kg <= df.quantity_kg)]
    if len(df) < 20:
        raise ValueError("At least 20 valid dataset rows are required.")
    df["month"] = df.record_date.dt.month
    df["day_of_year"] = df.record_date.dt.dayofyear
    print(f"Loaded {len(df):,} valid records from {source}.")
    return df


def split_and_fit(model, X, y, label):
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
    model.fit(X_train, y_train)
    pred = model.predict(X_test)
    print(f"{label} | MAE: {mean_absolute_error(y_test, pred):.3f} | R2: {r2_score(y_test, pred):.3f}")
    return model


def train_all(df):
    # Linear Regression: predict expected quantity from date, category and location.
    waste_features = ["month", "day_of_year", "waste_type", "location"]
    waste_pre = ColumnTransformer([("category", OneHotEncoder(handle_unknown="ignore"), ["waste_type", "location"])], remainder="passthrough")
    waste_model = Pipeline([("preprocessor", waste_pre), ("regressor", LinearRegression())])
    waste_model = split_and_fit(waste_model, df[waste_features], df.quantity_kg, "Linear Regression")
    joblib.dump({"model": waste_model, "features": waste_features}, os.path.join(MODEL_DIR, "waste_model.pkl"))

    # Random Forest Regression: predict recycled waste quantity from the four
    # fields entered by Staff (category, total quantity, date and location).
    recycled_features = ["quantity_kg", "waste_type", "location", "month", "day_of_year"]
    recycled_pre = ColumnTransformer([("category", OneHotEncoder(handle_unknown="ignore"), ["waste_type", "location"])], remainder="passthrough")
    recycled_model = Pipeline([("preprocessor", recycled_pre), ("regressor", RandomForestRegressor(n_estimators=120, max_depth=16, min_samples_leaf=2, random_state=42, n_jobs=-1))])
    recycled_model = split_and_fit(recycled_model, df[recycled_features], df.recycled_kg, "Random Forest Recycling Prediction")
    joblib.dump({"model": recycled_model, "features": recycled_features}, os.path.join(MODEL_DIR, "recycled_model.pkl"))

    # Random Forest Regression: estimate carbon emissions.
    carbon_features = ["quantity_kg", "recycled_kg", "emission_factor", "waste_type", "location", "month"]
    carbon_pre = ColumnTransformer([("category", OneHotEncoder(handle_unknown="ignore"), ["waste_type", "location"])], remainder="passthrough")
    carbon_model = Pipeline([("preprocessor", carbon_pre), ("regressor", RandomForestRegressor(n_estimators=40, max_depth=12, min_samples_leaf=3, random_state=42, n_jobs=-1))])
    carbon_model = split_and_fit(carbon_model, df[carbon_features], df.carbon_emission_kg, "Random Forest Regression")
    joblib.dump({"model": carbon_model, "features": carbon_features}, os.path.join(MODEL_DIR, "carbon_model.pkl"))

    # Isolation Forest: flag unusually high/low combinations in waste records.
    anomaly_features = ["quantity_kg", "recycled_kg", "emission_factor", "month"]
    anomaly_model = IsolationForest(n_estimators=100, contamination=0.05, random_state=42, n_jobs=-1)
    anomaly_model.fit(df[anomaly_features])
    joblib.dump({"model": anomaly_model, "features": anomaly_features}, os.path.join(MODEL_DIR, "anomaly_model.pkl"))
    df["detected_anomaly"] = (anomaly_model.predict(df[anomaly_features]) == -1).astype(int)
    df.to_csv(os.path.join(DATA_DIR, "anomaly_results.csv"), index=False)
    print("Isolation Forest trained. Detected unusual records:", int(df.detected_anomaly.sum()))
    print("All models saved to:", MODEL_DIR)


if __name__ == "__main__":
    train_all(load_dataset())
