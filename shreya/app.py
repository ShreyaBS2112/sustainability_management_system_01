

from pathlib import Path
from datetime import date
import sqlite3, secrets, os
from flask import Flask, request, jsonify, g, send_from_directory
from flask_cors import CORS
from werkzeug.security import generate_password_hash, check_password_hash
from ml_engine import (
    predict_waste,
    predict_carbon,
    detect_anomaly,
    predict_recycled
)

BASE=Path(__file__).resolve().parent
DB=BASE/"smartwaste.db"
app=Flask(__name__,static_folder="static",static_url_path="/static")
CORS(app)

def db():
    if "db" not in g:
        g.db=sqlite3.connect(DB); g.db.row_factory=sqlite3.Row
        g.db.execute("PRAGMA foreign_keys=ON")
    return g.db

@app.teardown_appcontext
def close_db(error=None):
    c=g.pop("db",None)
    if c: c.close()

def init_db():
    c=sqlite3.connect(DB)
    c.executescript("""
    CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT NOT NULL,email TEXT UNIQUE NOT NULL,password_hash TEXT NOT NULL,role TEXT DEFAULT 'staff',token TEXT);
    CREATE TABLE IF NOT EXISTS waste_records(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER NOT NULL,waste_type TEXT NOT NULL,quantity_kg REAL NOT NULL,recycled_kg REAL DEFAULT 0,location TEXT NOT NULL,record_date TEXT NOT NULL,emission_factor REAL NOT NULL,FOREIGN KEY(user_id) REFERENCES users(id));
    """)
    # Add account status to databases created by earlier project versions.
    columns = [row[1] for row in c.execute("PRAGMA table_info(users)").fetchall()]
    if "is_active" not in columns:
        c.execute("ALTER TABLE users ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1")

    c.commit()
    c.close()


def who():
    a=request.headers.get("Authorization","")
    if not a.startswith("Bearer "): return None
    r = db().execute(
        "SELECT id,name,email,role,is_active FROM users WHERE token=?",
        (a[7:].strip(),)
    ).fetchone()

    if not r or not r["is_active"]:
        return None

    return dict(r)

def require_user():
    u=who()
    return (u,None) if u else (None,(jsonify(message="Please log in again."),401))

@app.get("/")
def home():
    return send_from_directory(BASE/"static","index.html")

@app.get("/api/health")
def health(): return jsonify(status="running",service="SmartWasteCarbon API")

@app.post("/api/register")
def register():
    d=request.get_json(silent=True) or {}
    name=str(d.get("name","")).strip(); email=str(d.get("email","")).strip().lower(); pw=str(d.get("password",""))
    if not name or "@" not in email or len(pw)<8: return jsonify(message="Enter name, valid email and password of at least 8 characters."),400
    try:
        db().execute("INSERT INTO users(name,email,password_hash) VALUES(?,?,?)",(name,email,generate_password_hash(pw))); db().commit()
    except sqlite3.IntegrityError: return jsonify(message="Email already registered."),409
    return jsonify(message="Account created. Please log in."),201

@app.post("/api/login")
def login():
    d=request.get_json(silent=True) or {}; email=str(d.get("email","")).strip().lower(); pw=str(d.get("password",""))
    r=db().execute("SELECT * FROM users WHERE email=?",(email,)).fetchone()
    if not r or not check_password_hash(r["password_hash"], pw):
        return jsonify(message="Invalid email or password."), 401

    if not r["is_active"]:
        return jsonify(message="Your account is deactivated. Contact an administrator."), 403

    t = secrets.token_urlsafe(32)
    db().execute("UPDATE users SET token=? WHERE id=?", (t, r["id"]))
    db().commit()

    return jsonify(
        token=t,
        user={
            "id": r["id"],
            "name": r["name"],
            "email": r["email"],
            "role": r["role"],
            "is_active": r["is_active"]
        }
    )

@app.post("/api/logout")
def logout():
    u=who()
    if u: db().execute("UPDATE users SET token=NULL WHERE id=?",(u["id"],)); db().commit()
    return jsonify(message="Logged out.")

@app.get("/api/me")
def me():
    u,e=require_user()
    return e if e else jsonify(user=u)

@app.get("/api/waste")
def waste_list():
    u,e=require_user()
    if e: return e
    if u["role"] == "admin":
        rows=db().execute("""SELECT w.id,w.user_id,u.name AS staff_name,w.waste_type,w.quantity_kg,w.recycled_kg,w.location,w.record_date,w.emission_factor
                            FROM waste_records w JOIN users u ON u.id=w.user_id ORDER BY w.record_date DESC,w.id DESC""").fetchall()
    else:
        rows=db().execute("SELECT id,user_id,waste_type,quantity_kg,recycled_kg,location,record_date,emission_factor FROM waste_records WHERE user_id=? ORDER BY record_date DESC,id DESC",(u["id"],)).fetchall()
    return jsonify([dict(x) for x in rows])

# Dataset-derived median emission factors (kg CO2e per kg waste).
# Values are calculated from the supplied 50,000-row training dataset.
EMISSION_FACTORS = {"Food": 1.9, "Plastic": 3.2, "Paper": 1.2, "Metal": 1.1, "Glass": 0.85, "E-waste": 2.5, "Other": 0.5}

@app.post("/api/waste")
def waste_add():
    u,e=require_user()
    if e: return e
    d=request.get_json(silent=True) or {}
    try:
        wt=str(d.get("waste_type", "")).strip()
        q=float(d.get("quantity_kg", 0))
        if not wt or q<=0: raise ValueError()
        # Date and location are entered by the user (defaults: today / "Campus").
        # Recycled amount and emission factor are system-generated.
        dt=str(d.get("record_date") or date.today().isoformat()).strip()
        date.fromisoformat(dt)
        loc=str(d.get("location") or "Campus").strip() or "Campus"
        factor=EMISSION_FACTORS.get(wt, EMISSION_FACTORS["Other"])
        # Predict recycled quantity from the trained recycling regression model.
        rec=predict_recycled({"waste_type": wt, "quantity_kg": q, "record_date": dt, "location": loc})
        rec=round(min(max(rec, 0.0), q), 2)
    except (TypeError,ValueError):
        return jsonify(message="Select a waste category, enter a quantity greater than zero and a valid date."),400
    db().execute("INSERT INTO waste_records(user_id,waste_type,quantity_kg,recycled_kg,location,record_date,emission_factor) VALUES(?,?,?,?,?,?,?)",(u["id"],wt,q,rec,loc,dt,factor))
    db().commit()
    return jsonify(message="Waste record saved. Recycled quantity was predicted by the trained Machine Learning model.", predicted_recycled_kg=rec, remaining_waste_kg=round(max(q-rec,0),2), recycling_rate_percent=round((rec/q)*100,2), emission_factor=factor, carbon_emission_kg=round(q*factor,2)),201

@app.delete("/api/waste/<int:rid>")
def waste_delete(rid):
    u,e=require_user()
    if e: return e
    if u["role"] == "admin":
        cur=db().execute("DELETE FROM waste_records WHERE id=?",(rid,))
    else:
        cur=db().execute("DELETE FROM waste_records WHERE id=? AND user_id=?",(rid,u["id"]))
    db().commit()
    return (jsonify(message="Record not found."),404) if not cur.rowcount else jsonify(message="Record deleted.")

@app.get("/api/dashboard")
def dashboard():
    u,e=require_user()
    if e: return e
    if u["role"] == "admin":
        r=db().execute("SELECT COUNT(*) total_records,COALESCE(SUM(quantity_kg),0) total_waste_kg,COALESCE(SUM(recycled_kg),0) total_recycled_kg,COALESCE(SUM(quantity_kg*emission_factor),0) total_carbon_kg FROM waste_records").fetchone()
        staff=db().execute("SELECT u.id,u.name,COUNT(w.id) records,COALESCE(SUM(w.quantity_kg),0) waste_kg,COALESCE(SUM(w.recycled_kg),0) recycled_kg,COALESCE(SUM(w.quantity_kg*w.emission_factor),0) carbon_kg FROM users u LEFT JOIN waste_records w ON w.user_id=u.id GROUP BY u.id,u.name ORDER BY waste_kg DESC").fetchall()
    else:
        r=db().execute("SELECT COUNT(*) total_records,COALESCE(SUM(quantity_kg),0) total_waste_kg,COALESCE(SUM(recycled_kg),0) total_recycled_kg,COALESCE(SUM(quantity_kg*emission_factor),0) total_carbon_kg FROM waste_records WHERE user_id=?",(u["id"],)).fetchone()
        staff=[]
    return jsonify(summary=dict(r),scope="all_users" if u["role"]=="admin" else "own_records",staff=[dict(x) for x in staff])

@app.get("/api/trends")
def get_trends():
    u,e=require_user()
    if e: return e
    period=request.args.get("period","monthly")
    formats={"daily":"%Y-%m-%d","weekly":"%Y-W%W","monthly":"%Y-%m","yearly":"%Y"}
    if period not in formats: return jsonify(message="Invalid period"),400
    date_format=formats[period]
    if u["role"] == "admin":
        rows=db().execute(f"""SELECT strftime('{date_format}',record_date) AS period,ROUND(SUM(quantity_kg),2) AS waste_kg,ROUND(SUM(quantity_kg*emission_factor),2) AS carbon_kg FROM waste_records GROUP BY period ORDER BY period ASC""").fetchall()
    else:
        rows=db().execute(f"""SELECT strftime('{date_format}',record_date) AS period,ROUND(SUM(quantity_kg),2) AS waste_kg,ROUND(SUM(quantity_kg*emission_factor),2) AS carbon_kg FROM waste_records WHERE user_id=? GROUP BY period ORDER BY period ASC""",(u["id"],)).fetchall()
    return jsonify(period=period,trends=[dict(row) for row in rows],scope="all_users" if u["role"]=="admin" else "own_records")


def require_admin():
    u, error = require_user()
    if error:
        return None, error
    if u["role"] != "admin":
        return None, (jsonify(message="Admin access required."), 403)
    return u, None


@app.get("/api/dataset/status")
def dataset_status():
    admin,error=require_admin()
    if error: return error
    row=db().execute("SELECT COUNT(*) AS total,MIN(record_date) AS first_date,MAX(record_date) AS last_date FROM training_dataset").fetchone()
    return jsonify(records=row["total"],first_date=row["first_date"],last_date=row["last_date"],purpose="Reference/training data; excluded from live campus totals.")


def active_admin_count():
    row = db().execute(
        "SELECT COUNT(*) AS total FROM users WHERE role='admin' AND is_active=1"
    ).fetchone()
    return row["total"]


@app.get("/api/users")
def users():
    admin, error = require_admin()
    if error:
        return error

    rows = db().execute(
        "SELECT id,name,email,role,is_active FROM users ORDER BY id"
    ).fetchall()
    return jsonify([dict(row) for row in rows])


@app.post("/api/users")
def create_user():
    admin, error = require_admin()
    if error:
        return error

    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))
    role = str(data.get("role", "staff")).strip().lower()

    if not name or "@" not in email or len(password) < 8:
        return jsonify(
            message="Enter a name, valid email and password with at least 8 characters."
        ), 400

    if role not in ("admin", "staff"):
        return jsonify(message="Role must be admin or staff."), 400

    try:
        db().execute(
            """INSERT INTO users(name,email,password_hash,role,is_active)
               VALUES(?,?,?,?,1)""",
            (name, email, generate_password_hash(password), role)
        )
        db().commit()
    except sqlite3.IntegrityError:
        return jsonify(message="This email address is already registered."), 409

    return jsonify(message="User account created successfully."), 201


@app.patch("/api/users/<int:user_id>")
def update_user(user_id):
    admin, error = require_admin()
    if error:
        return error

    data = request.get_json(silent=True) or {}
    target = db().execute(
        "SELECT id,role,is_active FROM users WHERE id=?",
        (user_id,)
    ).fetchone()

    if not target:
        return jsonify(message="User not found."), 404

    new_role = data.get("role", target["role"])
    new_active = data.get("is_active", target["is_active"])

    if new_role not in ("admin", "staff"):
        return jsonify(message="Role must be admin or staff."), 400

    if new_active not in (0, 1, True, False):
        return jsonify(message="is_active must be true or false."), 400

    new_active = int(new_active)

    # Do not allow an administrator to remove their own admin access.
    if target["id"] == admin["id"] and (new_role != "admin" or new_active == 0):
        return jsonify(message="You cannot remove or deactivate your own admin account."), 400

    removing_active_admin = (
        target["role"] == "admin"
        and target["is_active"] == 1
        and (new_role != "admin" or new_active == 0)
    )

    if removing_active_admin and active_admin_count() <= 1:
        return jsonify(message="At least one active administrator must remain."), 400

    db().execute(
        "UPDATE users SET role=?,is_active=?,token=CASE WHEN ?=0 THEN NULL ELSE token END WHERE id=?",
        (new_role, new_active, new_active, user_id)
    )
    db().commit()

    return jsonify(message="User account updated successfully.")


@app.delete("/api/users/<int:user_id>")
def delete_user(user_id):
    admin, error = require_admin()
    if error:
        return error

    target = db().execute(
        "SELECT id,role,is_active FROM users WHERE id=?",
        (user_id,)
    ).fetchone()

    if not target:
        return jsonify(message="User not found."), 404

    if target["id"] == admin["id"]:
        return jsonify(message="You cannot delete your own admin account."), 400

    if target["role"] == "admin" and target["is_active"] and active_admin_count() <= 1:
        return jsonify(message="You cannot delete the last active administrator."), 400

    # Remove the user's waste records first, then their account.
    db().execute("DELETE FROM waste_records WHERE user_id=?", (user_id,))
    db().execute("DELETE FROM users WHERE id=?", (user_id,))
    db().commit()

    return jsonify(message="User account and their waste records were deleted.")


@app.get("/api/alerts")
def get_alerts():
    u, e = require_user()
    if e:
        return e

    if u["role"] == "admin":
        rows=db().execute("SELECT id,waste_type,quantity_kg,recycled_kg,location,record_date,emission_factor FROM waste_records ORDER BY record_date DESC").fetchall()
    else:
        rows=db().execute("SELECT id,waste_type,quantity_kg,recycled_kg,location,record_date,emission_factor FROM waste_records WHERE user_id=? ORDER BY record_date DESC",(u["id"],)).fetchall()

    alerts = []

    if not rows:
        alerts.append({
            "type": "info",
            "title": "No waste records",
            "message": "Add waste records to start monitoring."
        })

    total_waste = sum(r["quantity_kg"] for r in rows)
    total_recycled = sum(r["recycled_kg"] for r in rows)

    # Check recycling rate
    if total_waste > 0:
        rate = (total_recycled / total_waste) * 100

        if rate < 30:
            alerts.append({
                "type": "warning",
                "title": "Low recycling rate",
                "message": f"Your recycling rate is {rate:.1f}%. Try to reach 30%."
            })

    # Check high carbon emissions
    for r in rows:
        carbon = r["quantity_kg"] * r["emission_factor"]

        if carbon > 25:
            alerts.append({
                "type": "danger",
                "title": "High carbon emission",
                "message": (
                    f"{r['waste_type']} at {r['location']} "
                    f"has estimated emissions of {carbon:.2f} kg."
                )
            })

    return jsonify(alerts=alerts, count=len(alerts))


# ML model status
@app.get("/api/ml/status")
def ml_status():
    from pathlib import Path
    ready=all((BASE/"models"/name).exists() for name in ("waste_model.pkl","carbon_model.pkl","anomaly_model.pkl"))
    return jsonify(trained=ready,algorithms=["Linear Regression","Random Forest Regression","Isolation Forest"],note="Run Analysis uses the saved trained models." if ready else "Run python train_models.py to train the models.")


# Waste, carbon and anomaly analysis
@app.post("/api/ml/analyze")
def analyze():
    u,e=require_user()
    if e: return e
    if u["role"] == "admin":
        rs=[dict(r) for r in db().execute("SELECT * FROM waste_records ORDER BY record_date,id").fetchall()]
    else:
        rs=[dict(r) for r in db().execute("SELECT * FROM waste_records WHERE user_id=? ORDER BY record_date,id",(u["id"],)).fetchall()]
    if not rs: return jsonify(message="Add a waste record before running analysis."),400
    try:
        from datetime import timedelta
        from ml_engine import predict_waste,predict_carbon,detect_anomaly
        tomorrow=(date.today()+timedelta(days=1)).isoformat()
        latest=rs[-1]
        forecast_input={"record_date":tomorrow,"waste_type":latest["waste_type"],"location":latest["location"]}
        waste_forecast=predict_waste(forecast_input)
        carbon_inputs=[]
        anomaly_records=[]
        for row in rs:
            features={**row,"record_date":row["record_date"]}
            carbon_inputs.append(predict_carbon(features))
            result=detect_anomaly(features)
            anomaly_records.append({"id":row["id"],"date":row["record_date"],"waste_type":row["waste_type"],"quantity_kg":row["quantity_kg"],"status":result["status"]})
        return jsonify(
            waste_prediction={"algorithm":"Trained Linear Regression","next_day_waste_kg":waste_forecast},
            carbon_prediction={"algorithm":"Trained Random Forest Regression","predicted_carbon_kg":round(sum(carbon_inputs)/len(carbon_inputs),2)},
            anomaly_detection={"algorithm":"Trained Isolation Forest","anomaly_count":sum(x["status"]=="Unusual" for x in anomaly_records),"records":anomaly_records},
            model_source="models/*.pkl"
        )
    except Exception as error:
        return jsonify(message="Trained ML models are not ready. Run python train_models.py. Details: "+str(error)),500

@app.get("/api/export")
def export():
    u,e=require_user()
    if e: return e
    if u["role"] == "admin":
        rows=db().execute("SELECT u.name AS staff_name,w.waste_type,w.quantity_kg,w.recycled_kg,w.location,w.record_date,w.emission_factor FROM waste_records w JOIN users u ON u.id=w.user_id ORDER BY w.record_date").fetchall()
    else:
        rows=db().execute("SELECT waste_type,quantity_kg,recycled_kg,location,record_date,emission_factor FROM waste_records WHERE user_id=? ORDER BY record_date",(u["id"],)).fetchall()
    return jsonify([dict(r) for r in rows])


# ==========================================
# MACHINE LEARNING API ROUTES
# ==========================================

@app.route("/api/ml/predict-waste", methods=["POST"])
def ml_predict_waste():
    try:
        data = request.get_json(silent=True) or {}

        required = ["waste_type", "location"]
        missing = [key for key in required if not data.get(key)]

        if missing:
            return jsonify({
                "success": False,
                "error": f"Missing fields: {missing}"
            }), 400

        result = predict_waste(data)

        return jsonify({
            "success": True,
            "algorithm": "Linear Regression",
            "predicted_waste_kg": result
        })

    except Exception as error:
        return jsonify({
            "success": False,
            "error": str(error)
        }), 400


@app.route("/api/ml/predict-carbon", methods=["POST"])
def ml_predict_carbon():
    try:
        data = request.get_json(silent=True) or {}

        required = [
            "quantity_kg",
            "waste_type",
            "location",
            "emission_factor"
        ]

        missing = [
            key for key in required
            if key not in data or data[key] in (None, "")
        ]

        if missing:
            return jsonify({
                "success": False,
                "error": f"Missing fields: {missing}"
            }), 400

        result = predict_carbon(data)

        return jsonify({
            "success": True,
            "algorithm": "Random Forest Regression",
            "estimated_carbon_kg": result
        })

    except Exception as error:
        return jsonify({
            "success": False,
            "error": str(error)
        }), 400


@app.route("/api/ml/detect-anomaly", methods=["POST"])
def ml_detect_anomaly():
    try:
        data = request.get_json(silent=True) or {}

        if "quantity_kg" not in data:
            return jsonify({
                "success": False,
                "error": "quantity_kg is required"
            }), 400

        result = detect_anomaly(data)

        return jsonify({
            "success": True,
            "algorithm": "Isolation Forest",
            "anomaly": result["status"],
            "anomaly_value": result["anomaly_value"]
        })

    except Exception as error:
        return jsonify({
            "success": False,
            "error": str(error)
        }), 400




init_db()
if __name__=="__main__":
    port=int(os.environ.get("PORT","5000"))
    print(f"SmartWasteCarbon running at http://127.0.0.1:{port}")
    app.run(host="127.0.0.1",port=port,debug=False,use_reloader=False)
