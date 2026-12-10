import math
import os
import random
import time
from collections import defaultdict
from datetime import datetime
from functools import wraps
from typing import Optional
from urllib.parse import urlparse

from flask import (
    Flask,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import check_password_hash

from config import Config
from database import get_db_connection, init_db
from restore_db import restore_sqlite_database
from services import (
    classify_soil_health,
    compute_climate_metrics,
    evaluate_irrigation_decision,
    recommend_crops,
    validate_soil_reading,
)


def _is_safe_next_url(target: Optional[str]) -> bool:
    """Allow only local relative redirect paths (prevent open redirects)."""
    if not target or not target.startswith("/") or target.startswith("//"):
        return False
    parsed = urlparse(target)
    return not parsed.scheme and not parsed.netloc


def _parse_finite_float(raw, field_name: str, min_val: Optional[float] = None, max_val: Optional[float] = None) -> float:
    """Parse a finite float and validate optional inclusive bounds."""
    try:
        val = float(raw)
    except (TypeError, ValueError):
        raise ValueError(f"{field_name} must be a valid number.")
    if not math.isfinite(val):
        raise ValueError(f"{field_name} must be a finite number.")
    if min_val is not None and val < min_val:
        raise ValueError(f"{field_name} must be >= {min_val}.")
    if max_val is not None and val > max_val:
        raise ValueError(f"{field_name} must be <= {max_val}.")
    return val


def _clean_text(raw, field_name: str, max_len: int = 120, required: bool = False, default: str = "") -> str:
    """Normalize and bound string inputs."""
    text = str(raw if raw is not None else default).strip()
    if required and not text:
        raise ValueError(f"{field_name} is required.")
    if len(text) > max_len:
        raise ValueError(f"{field_name} must be at most {max_len} characters.")
    return text


def _validate_iso_date(raw: str) -> str:
    """Validate YYYY-MM-DD date string."""
    try:
        datetime.strptime(raw, "%Y-%m-%d")
    except ValueError:
        raise ValueError("Planted date must be in YYYY-MM-DD format.")
    return raw


def create_app(test_config: Optional[dict] = None) -> Flask:
    """Create and configure the Flask application instance."""
    app = Flask(__name__)
    app.config.from_object(Config)

    if test_config:
        app.config.update(test_config)

    if not app.config.get("TESTING") and app.config.get("IS_PRODUCTION"):
        app.config["DEBUG"] = False
        if not app.config.get("SECRET_KEY") or app.config["SECRET_KEY"] == Config.DEV_SECRET_KEY:
            raise RuntimeError("SECRET_KEY environment variable must be set in production.")

    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)

    failed_login_attempts = defaultdict(list)
    login_window_sec = 300
    max_login_attempts = 10

    restore_source = app.config.get("RESTORE_DB_SOURCE", "")
    if restore_source and os.path.isfile(restore_source):
        restore_sqlite_database(restore_source, app.config["DATABASE_PATH"], overwrite=False)

    init_db(
        app.config["DATABASE_PATH"],
        admin_username=app.config["ADMIN_USERNAME"],
        admin_password=app.config["ADMIN_PASSWORD"],
        admin_name=app.config["ADMIN_FULL_NAME"],
    )

    def get_db():
        if "db" not in g:
            g.db = get_db_connection(app.config["DATABASE_PATH"])
        return g.db

    @app.teardown_appcontext
    def close_db(exception=None):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    def login_required(view):
        @wraps(view)
        def wrapped_view(*args, **kwargs):
            if "user_id" not in session:
                if request.path.startswith("/api/"):
                    return jsonify({"error": "Authentication required."}), 401
                flash("Please sign in as administrator to access that page.", "warning")
                return redirect(url_for("login", next=request.path))
            return view(*args, **kwargs)

        return wrapped_view

    @app.context_processor
    def inject_globals():
        return {
            "current_user": session.get("full_name"),
            "current_username": session.get("username"),
            "is_authenticated": "user_id" in session,
            "current_year": datetime.now().year,
            "show_demo_hint": app.config.get("SHOW_DEMO_HINT", False),
        }

    @app.after_request
    def add_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'",
        )
        return response

    @app.route("/favicon.ico")
    def favicon():
        return "", 204

    # ------------------------------------------------------------------
    # Page Routes
    # ------------------------------------------------------------------

    @app.route("/")
    def home():
        db = get_db()
        latest_soil = db.execute(
            "SELECT * FROM soil_readings ORDER BY recorded_at DESC, id DESC LIMIT 1"
        ).fetchone()
        latest_climate = db.execute(
            "SELECT * FROM climate_readings ORDER BY recorded_at DESC, id DESC LIMIT 1"
        ).fetchone()
        crop_count = db.execute("SELECT COUNT(*) FROM crops").fetchone()[0]
        irrigation = db.execute("SELECT * FROM irrigation_settings WHERE id = 1").fetchone()
        return render_template(
            "index.html",
            latest_soil=latest_soil,
            latest_climate=latest_climate,
            crop_count=crop_count,
            irrigation=irrigation,
        )

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if "user_id" in session:
            return redirect(url_for("dashboard"))

        if request.method == "POST":
            client_ip = request.remote_addr or "unknown"
            now_ts = time.time()
            recent_failures = [
                ts for ts in failed_login_attempts[client_ip] if now_ts - ts < login_window_sec
            ]
            failed_login_attempts[client_ip] = recent_failures

            if len(recent_failures) >= max_login_attempts:
                flash("Too many failed login attempts. Please wait a few minutes and try again.", "danger")
                return render_template("login.html"), 429

            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")

            db = get_db()
            user = db.execute(
                "SELECT * FROM users WHERE username = ?", (username,)
            ).fetchone()

            if user and check_password_hash(user["password_hash"], password):
                failed_login_attempts.pop(client_ip, None)
                session.clear()
                session["user_id"] = user["id"]
                session["username"] = user["username"]
                session["full_name"] = user["full_name"]
                session["role"] = user["role"]
                flash(f"Welcome back, {user['full_name']}.", "success")
                next_url = request.args.get("next")
                if _is_safe_next_url(next_url):
                    return redirect(next_url)
                return redirect(url_for("dashboard"))

            failed_login_attempts[client_ip].append(now_ts)
            flash("Invalid username or password. Please try again.", "danger")

        return render_template("login.html")

    @app.route("/logout")
    def logout():
        session.clear()
        flash("You have been signed out.", "info")
        return redirect(url_for("home"))

    @app.route("/dashboard")
    @login_required
    def dashboard():
        return render_template("dashboard.html")

    @app.route("/crops")
    @login_required
    def crops_page():
        return render_template("crops.html")

    @app.route("/soil")
    @login_required
    def soil_page():
        return render_template("soil.html")

    @app.route("/climate")
    @login_required
    def climate_page():
        return render_template("climate.html")

    @app.route("/irrigation")
    @login_required
    def irrigation_page():
        return render_template("irrigation.html")

    @app.route("/recommendations")
    @login_required
    def recommendations_page():
        return render_template("recommendation.html")

    # ------------------------------------------------------------------
    # REST API Routes
    # ------------------------------------------------------------------

    @app.route("/api/health")
    def api_health():
        db = get_db()
        db.execute("SELECT 1").fetchone()
        return jsonify({"status": "ok", "timestamp": datetime.now().isoformat()})

    @app.route("/api/dashboard/summary")
    @login_required
    def api_dashboard_summary():
        db = get_db()
        crops = [dict(r) for r in db.execute("SELECT * FROM crops ORDER BY id DESC").fetchall()]
        soil_rows = [
            dict(r)
            for r in db.execute(
                "SELECT * FROM soil_readings ORDER BY recorded_at DESC, id DESC LIMIT 12"
            ).fetchall()
        ]
        climate_rows = [
            dict(r)
            for r in db.execute(
                "SELECT * FROM climate_readings ORDER BY recorded_at DESC, id DESC LIMIT 12"
            ).fetchall()
        ]
        irrigation = dict(
            db.execute("SELECT * FROM irrigation_settings WHERE id = 1").fetchone()
        )
        recent_logs = [
            dict(r)
            for r in db.execute(
                "SELECT * FROM irrigation_logs ORDER BY created_at DESC, id DESC LIMIT 6"
            ).fetchall()
        ]
        alerts = [
            dict(r)
            for r in db.execute(
                "SELECT * FROM alerts WHERE resolved = 0 ORDER BY id DESC LIMIT 5"
            ).fetchall()
        ]
        total_water = db.execute(
            "SELECT COALESCE(SUM(water_used_liters), 0) FROM irrigation_logs"
        ).fetchone()[0]

        latest_soil = soil_rows[0] if soil_rows else None
        latest_climate = climate_rows[0] if climate_rows else None
        avg_moisture = (
            round(sum(r["moisture"] for r in soil_rows) / len(soil_rows), 1)
            if soil_rows
            else 0.0
        )
        avg_accuracy = (
            round(sum(r["accuracy_score"] for r in soil_rows) / len(soil_rows), 1)
            if soil_rows
            else 100.0
        )

        return jsonify(
            {
                "kpis": {
                    "active_crops": len(crops),
                    "total_acres": round(sum(c["area_acres"] for c in crops), 1),
                    "avg_moisture": avg_moisture,
                    "sensor_accuracy": avg_accuracy,
                    "latest_soil": latest_soil,
                    "latest_climate": latest_climate,
                    "pump_status": irrigation["pump_status"],
                    "irrigation_mode": irrigation["mode"],
                    "total_water_liters": round(total_water, 1),
                },
                "soil_trend": list(reversed(soil_rows)),
                "climate_trend": list(reversed(climate_rows)),
                "recent_logs": recent_logs,
                "alerts": alerts,
                "crops_preview": crops[:5],
            }
        )

    # --- Crops CRUD ---

    @app.route("/api/crops", methods=["GET", "POST"])
    @login_required
    def api_crops():
        db = get_db()
        if request.method == "GET":
            rows = db.execute("SELECT * FROM crops ORDER BY id DESC").fetchall()
            return jsonify([dict(r) for r in rows])

        data = request.get_json(silent=True) or {}
        try:
            name = _clean_text(data.get("name", ""), "Crop name", max_len=80, required=True)
            variety = _clean_text(data.get("variety", ""), "Variety", max_len=80)
            field_zone = _clean_text(data.get("field_zone") or "Zone A", "Field zone", max_len=40, required=True)
            planted_date = _validate_iso_date(
                _clean_text(data.get("planted_date") or datetime.now().strftime("%Y-%m-%d"), "Planted date", max_len=10, required=True)
            )
            growth_stage = _clean_text(data.get("growth_stage") or "Seedling", "Growth stage", max_len=40, required=True)
            status = _clean_text(data.get("status") or "Healthy", "Status", max_len=30, required=True)
            if status not in ("Healthy", "Needs Attention", "Harvest Ready"):
                raise ValueError("Status must be Healthy, Needs Attention, or Harvest Ready.")
            notes = _clean_text(data.get("notes", ""), "Notes", max_len=300)
            area_acres = _parse_finite_float(data.get("area_acres", 1.0), "Area (acres)", 0.01, 10000.0)
            target_min = _parse_finite_float(data.get("target_moisture_min", 40.0), "Target moisture min", 0.0, 99.0)
            target_max = _parse_finite_float(data.get("target_moisture_max", 70.0), "Target moisture max", 1.0, 100.0)
            if target_min >= target_max:
                raise ValueError("Target moisture min must be less than target moisture max.")
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

        cur = db.execute(
            """
            INSERT INTO crops
            (name, variety, field_zone, area_acres, planted_date, growth_stage, target_moisture_min, target_moisture_max, status, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (name, variety, field_zone, area_acres, planted_date, growth_stage, target_min, target_max, status, notes),
        )
        db.commit()
        created = db.execute("SELECT * FROM crops WHERE id = ?", (cur.lastrowid,)).fetchone()
        return jsonify(dict(created)), 201

    @app.route("/api/crops/<int:crop_id>", methods=["PUT", "DELETE"])
    @login_required
    def api_crop_detail(crop_id: int):
        db = get_db()
        existing = db.execute("SELECT * FROM crops WHERE id = ?", (crop_id,)).fetchone()
        if not existing:
            return jsonify({"error": "Crop not found."}), 404

        if request.method == "DELETE":
            db.execute("DELETE FROM crops WHERE id = ?", (crop_id,))
            db.commit()
            return jsonify({"deleted": crop_id})

        data = request.get_json(silent=True) or {}
        try:
            name = _clean_text(data.get("name", existing["name"]), "Crop name", max_len=80, required=True)
            variety = _clean_text(data.get("variety", existing["variety"]), "Variety", max_len=80)
            field_zone = _clean_text(data.get("field_zone", existing["field_zone"]), "Field zone", max_len=40, required=True)
            planted_date = _validate_iso_date(
                _clean_text(data.get("planted_date", existing["planted_date"]), "Planted date", max_len=10, required=True)
            )
            growth_stage = _clean_text(data.get("growth_stage", existing["growth_stage"]), "Growth stage", max_len=40, required=True)
            status = _clean_text(data.get("status", existing["status"]), "Status", max_len=30, required=True)
            if status not in ("Healthy", "Needs Attention", "Harvest Ready"):
                raise ValueError("Status must be Healthy, Needs Attention, or Harvest Ready.")
            notes = _clean_text(data.get("notes", existing["notes"]), "Notes", max_len=300)
            area_acres = _parse_finite_float(data.get("area_acres", existing["area_acres"]), "Area (acres)", 0.01, 10000.0)
            target_min = _parse_finite_float(data.get("target_moisture_min", existing["target_moisture_min"]), "Target moisture min", 0.0, 99.0)
            target_max = _parse_finite_float(data.get("target_moisture_max", existing["target_moisture_max"]), "Target moisture max", 1.0, 100.0)
            if target_min >= target_max:
                raise ValueError("Target moisture min must be less than target moisture max.")
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

        db.execute(
            """
            UPDATE crops
            SET name = ?, variety = ?, field_zone = ?, area_acres = ?, planted_date = ?,
                growth_stage = ?, target_moisture_min = ?, target_moisture_max = ?, status = ?, notes = ?
            WHERE id = ?
            """,
            (
                name,
                variety,
                field_zone,
                area_acres,
                planted_date,
                growth_stage,
                target_min,
                target_max,
                status,
                notes,
                crop_id,
            ),
        )
        db.commit()
        updated = db.execute("SELECT * FROM crops WHERE id = ?", (crop_id,)).fetchone()
        return jsonify(dict(updated))

    # --- Soil Monitoring ---

    @app.route("/api/soil", methods=["GET", "POST"])
    @login_required
    def api_soil():
        db = get_db()
        if request.method == "GET":
            zone = request.args.get("zone", "").strip()
            if zone:
                rows = db.execute(
                    "SELECT * FROM soil_readings WHERE zone = ? ORDER BY recorded_at DESC, id DESC LIMIT 30",
                    (zone,),
                ).fetchall()
            else:
                rows = db.execute(
                    "SELECT * FROM soil_readings ORDER BY recorded_at DESC, id DESC LIMIT 30"
                ).fetchall()
            readings = [dict(r) for r in rows]
            latest = readings[0] if readings else None
            health = classify_soil_health(latest) if latest else None
            return jsonify({"readings": readings, "latest": latest, "health": health})

        data = request.get_json(silent=True) or {}
        if data.get("simulate"):
            zone = str(data.get("zone", "Zone A")).strip() or "Zone A"
            data = {
                "zone": zone,
                "moisture": round(random.uniform(28.0, 68.0), 1),
                "ph": round(random.uniform(5.8, 7.3), 2),
                "nitrogen": round(random.uniform(45.0, 105.0), 1),
                "phosphorus": round(random.uniform(32.0, 68.0), 1),
                "potassium": round(random.uniform(35.0, 72.0), 1),
                "ec": round(random.uniform(0.9, 1.8), 2),
            }

        required = ("moisture", "ph", "nitrogen", "phosphorus", "potassium")
        for key in required:
            if key not in data or data[key] == "":
                return jsonify({"error": f"Missing required field: {key}"}), 400

        try:
            zone = _clean_text(data.get("zone") or "Zone A", "Field zone", max_len=40, required=True)
            accuracy_score, validation_note, is_anomaly = validate_soil_reading(data)
            moisture = _parse_finite_float(data["moisture"], "Moisture", 0.0, 100.0)
            ph = _parse_finite_float(data["ph"], "pH", 0.0, 14.0)
            nitrogen = _parse_finite_float(data["nitrogen"], "Nitrogen", 0.0, 300.0)
            phosphorus = _parse_finite_float(data["phosphorus"], "Phosphorus", 0.0, 300.0)
            potassium = _parse_finite_float(data["potassium"], "Potassium", 0.0, 300.0)
            ec = _parse_finite_float(data.get("ec", 1.2), "EC", 0.0, 10.0)
        except (TypeError, ValueError) as exc:
            return jsonify({"error": str(exc)}), 400

        recorded_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        cur = db.execute(
            """
            INSERT INTO soil_readings
            (zone, moisture, ph, nitrogen, phosphorus, potassium, ec, accuracy_score, is_anomaly, validation_note, recorded_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (zone, moisture, ph, nitrogen, phosphorus, potassium, ec, accuracy_score, is_anomaly, validation_note, recorded_at),
        )
        if is_anomaly:
            db.execute(
                "INSERT INTO alerts (category, severity, message, resolved, created_at) VALUES (?, ?, ?, 0, ?)",
                ("Soil", "warning", f"{zone}: {validation_note}", recorded_at),
            )
        db.commit()
        created = dict(db.execute("SELECT * FROM soil_readings WHERE id = ?", (cur.lastrowid,)).fetchone())
        return jsonify({"reading": created, "health": classify_soil_health(created)}), 201

    # --- Temperature & Humidity Monitoring ---

    @app.route("/api/climate", methods=["GET", "POST"])
    @login_required
    def api_climate():
        db = get_db()
        if request.method == "GET":
            rows = db.execute(
                "SELECT * FROM climate_readings ORDER BY recorded_at DESC, id DESC LIMIT 30"
            ).fetchall()
            readings = [dict(r) for r in rows]
            enriched = []
            for row in readings:
                metrics = compute_climate_metrics(
                    row["temperature"], row["humidity"], row["rainfall_probability"]
                )
                row.update(metrics)
                enriched.append(row)
            return jsonify({"readings": enriched, "latest": enriched[0] if enriched else None})

        data = request.get_json(silent=True) or {}
        if data.get("simulate"):
            data = {
                "zone": str(data.get("zone", "Main Weather Station")),
                "temperature": round(random.uniform(21.0, 34.5), 1),
                "humidity": round(random.uniform(45.0, 84.0), 1),
                "rainfall_probability": round(random.uniform(5.0, 75.0), 1),
                "wind_speed": round(random.uniform(4.0, 16.0), 1),
            }

        for key in ("temperature", "humidity"):
            if key not in data or data[key] == "":
                return jsonify({"error": f"Missing required field: {key}"}), 400

        try:
            zone = _clean_text(data.get("zone") or "Main Weather Station", "Station / Zone", max_len=60, required=True)
            temperature = _parse_finite_float(data["temperature"], "Temperature", -20.0, 60.0)
            humidity = _parse_finite_float(data["humidity"], "Humidity", 0.0, 100.0)
            rainfall_prob = _parse_finite_float(data.get("rainfall_probability", 15.0), "Rainfall probability", 0.0, 100.0)
            wind_speed = _parse_finite_float(data.get("wind_speed", 7.5), "Wind speed", 0.0, 150.0)
            metrics = compute_climate_metrics(temperature, humidity, rainfall_prob)
        except (TypeError, ValueError) as exc:
            return jsonify({"error": str(exc)}), 400

        recorded_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cur = db.execute(
            """
            INSERT INTO climate_readings
            (zone, temperature, humidity, rainfall_probability, wind_speed, condition, recorded_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (zone, temperature, humidity, rainfall_prob, wind_speed, metrics["condition"], recorded_at),
        )
        if temperature >= 34.0 or rainfall_prob >= 70.0:
            db.execute(
                "INSERT INTO alerts (category, severity, message, resolved, created_at) VALUES (?, ?, ?, 0, ?)",
                ("Climate", "info", f"{metrics['condition']}: {metrics['advisory']}", recorded_at),
            )
        db.commit()
        created = dict(db.execute("SELECT * FROM climate_readings WHERE id = ?", (cur.lastrowid,)).fetchone())
        created.update(metrics)
        return jsonify({"reading": created}), 201

    # --- Irrigation Management ---

    @app.route("/api/irrigation", methods=["GET"])
    @login_required
    def api_irrigation_status():
        db = get_db()
        settings = dict(db.execute("SELECT * FROM irrigation_settings WHERE id = 1").fetchone())
        logs = [
            dict(r)
            for r in db.execute(
                "SELECT * FROM irrigation_logs ORDER BY created_at DESC, id DESC LIMIT 25"
            ).fetchall()
        ]
        latest_soil = db.execute(
            "SELECT * FROM soil_readings WHERE zone = ? ORDER BY recorded_at DESC, id DESC LIMIT 1",
            (settings["active_zone"],),
        ).fetchone()
        if not latest_soil:
            latest_soil = db.execute(
                "SELECT * FROM soil_readings ORDER BY recorded_at DESC, id DESC LIMIT 1"
            ).fetchone()
        latest_climate = db.execute(
            "SELECT * FROM climate_readings ORDER BY recorded_at DESC, id DESC LIMIT 1"
        ).fetchone()
        total_water = db.execute(
            "SELECT COALESCE(SUM(water_used_liters), 0) FROM irrigation_logs"
        ).fetchone()[0]

        zone_water = [
            dict(r)
            for r in db.execute(
                "SELECT zone, ROUND(SUM(water_used_liters), 1) AS total_liters "
                "FROM irrigation_logs GROUP BY zone ORDER BY total_liters DESC"
            ).fetchall()
        ]

        return jsonify(
            {
                "settings": settings,
                "logs": logs,
                "latest_soil": dict(latest_soil) if latest_soil else None,
                "latest_climate": dict(latest_climate) if latest_climate else None,
                "total_water_liters": round(total_water, 1),
                "zone_water": zone_water,
            }
        )

    @app.route("/api/irrigation/settings", methods=["PUT"])
    @login_required
    def api_irrigation_settings():
        db = get_db()
        existing = dict(db.execute("SELECT * FROM irrigation_settings WHERE id = 1").fetchone())
        data = request.get_json(silent=True) or {}

        mode = str(data.get("mode", existing["mode"])).upper()
        if mode not in ("AUTO", "MANUAL"):
            return jsonify({"error": "Mode must be AUTO or MANUAL."}), 400

        try:
            threshold = _parse_finite_float(
                data.get("moisture_threshold", existing["moisture_threshold"]), "Moisture threshold", 5.0, 90.0
            )
            rain_cutoff = _parse_finite_float(
                data.get("rain_cutoff_probability", existing["rain_cutoff_probability"]), "Rain cutoff probability", 10.0, 100.0
            )
            flow_rate = _parse_finite_float(
                data.get("flow_rate_lpm", existing["flow_rate_lpm"]), "Flow rate (L/min)", 1.0, 500.0
            )
            duration = int(data.get("default_duration_min", existing["default_duration_min"]))
            if not (1 <= duration <= 240):
                raise ValueError("Default duration must be between 1 and 240 minutes.")
            active_zone = _clean_text(data.get("active_zone") or existing["active_zone"], "Active zone", max_len=40, required=True)
        except (TypeError, ValueError) as exc:
            return jsonify({"error": str(exc)}), 400

        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        db.execute(
            """
            UPDATE irrigation_settings
            SET mode = ?, moisture_threshold = ?, rain_cutoff_probability = ?,
                flow_rate_lpm = ?, default_duration_min = ?, active_zone = ?, last_updated = ?
            WHERE id = 1
            """,
            (mode, threshold, rain_cutoff, flow_rate, duration, active_zone, now_str),
        )
        db.commit()
        updated = dict(db.execute("SELECT * FROM irrigation_settings WHERE id = 1").fetchone())
        return jsonify({"settings": updated})

    @app.route("/api/irrigation/pump", methods=["POST"])
    @login_required
    def api_irrigation_pump():
        db = get_db()
        settings = dict(db.execute("SELECT * FROM irrigation_settings WHERE id = 1").fetchone())
        data = request.get_json(silent=True) or {}
        desired = str(data.get("status", "")).upper()
        if desired not in ("ON", "OFF"):
            return jsonify({"error": "Status must be 'ON' or 'OFF'."}), 400

        zone = str(data.get("zone", settings["active_zone"])).strip() or settings["active_zone"]
        try:
            duration = int(data.get("duration_min", settings["default_duration_min"]))
        except (TypeError, ValueError):
            return jsonify({"error": "Duration must be an integer."}), 400
        if duration <= 0 or duration > 240:
            return jsonify({"error": "Duration must be between 1 and 240 minutes."}), 400

        soil = db.execute(
            "SELECT * FROM soil_readings WHERE zone = ? ORDER BY recorded_at DESC, id DESC LIMIT 1",
            (zone,),
        ).fetchone()
        moisture_before = float(soil["moisture"]) if soil else 40.0
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        if desired == "ON":
            water_used = round(duration * float(settings["flow_rate_lpm"]), 1)
            moisture_after = round(min(85.0, moisture_before + min(18.0, duration * 0.55)), 1)
            action = "PUMP_ON"
            reason = str(data.get("reason") or f"Manual pump activation for {duration} min in {zone}")
        else:
            water_used = 0.0
            moisture_after = moisture_before
            duration = 0
            action = "PUMP_OFF"
            reason = str(data.get("reason") or f"Manual pump stop in {zone}")

        db.execute(
            "UPDATE irrigation_settings SET pump_status = ?, active_zone = ?, last_updated = ? WHERE id = 1",
            (desired, zone, now_str),
        )
        db.execute(
            """
            INSERT INTO irrigation_logs
            (zone, action, trigger_type, duration_min, water_used_liters, moisture_before, moisture_after, reason, created_at)
            VALUES (?, ?, 'MANUAL', ?, ?, ?, ?, ?, ?)
            """,
            (zone, action, duration, water_used, moisture_before, moisture_after, reason, now_str),
        )
        db.commit()

        updated_settings = dict(db.execute("SELECT * FROM irrigation_settings WHERE id = 1").fetchone())
        return jsonify({"settings": updated_settings, "water_used_liters": water_used})

    @app.route("/api/irrigation/auto-check", methods=["POST"])
    @login_required
    def api_irrigation_auto_check():
        db = get_db()
        settings = dict(db.execute("SELECT * FROM irrigation_settings WHERE id = 1").fetchone())
        zone = settings["active_zone"]

        soil = db.execute(
            "SELECT * FROM soil_readings WHERE zone = ? ORDER BY recorded_at DESC, id DESC LIMIT 1",
            (zone,),
        ).fetchone()
        if not soil:
            soil = db.execute(
                "SELECT * FROM soil_readings ORDER BY recorded_at DESC, id DESC LIMIT 1"
            ).fetchone()
        climate = db.execute(
            "SELECT * FROM climate_readings ORDER BY recorded_at DESC, id DESC LIMIT 1"
        ).fetchone()

        moisture = float(soil["moisture"]) if soil else 45.0
        rain_prob = float(climate["rainfall_probability"]) if climate else 15.0

        decision = evaluate_irrigation_decision(
            moisture=moisture,
            rainfall_prob=rain_prob,
            moisture_threshold=float(settings["moisture_threshold"]),
            rain_cutoff_probability=float(settings["rain_cutoff_probability"]),
        )
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        new_status = "ON" if decision["should_irrigate"] else "OFF"
        duration = int(settings["default_duration_min"]) if decision["should_irrigate"] else 0
        water_used = round(duration * float(settings["flow_rate_lpm"]), 1) if decision["should_irrigate"] else 0.0
        moisture_after = (
            round(min(85.0, moisture + min(18.0, duration * 0.55)), 1)
            if decision["should_irrigate"]
            else moisture
        )

        db.execute(
            "UPDATE irrigation_settings SET pump_status = ?, last_updated = ? WHERE id = 1",
            (new_status, now_str),
        )
        db.execute(
            """
            INSERT INTO irrigation_logs
            (zone, action, trigger_type, duration_min, water_used_liters, moisture_before, moisture_after, reason, created_at)
            VALUES (?, ?, 'AUTO', ?, ?, ?, ?, ?, ?)
            """,
            (
                zone,
                decision["recommended_action"],
                duration,
                water_used,
                moisture,
                moisture_after,
                decision["reason"],
                now_str,
            ),
        )
        db.commit()

        updated_settings = dict(db.execute("SELECT * FROM irrigation_settings WHERE id = 1").fetchone())
        return jsonify({"decision": decision, "settings": updated_settings, "water_used_liters": water_used})

    # --- Alerts ---

    @app.route("/api/alerts/<int:alert_id>/resolve", methods=["POST"])
    @login_required
    def api_resolve_alert(alert_id: int):
        db = get_db()
        cur = db.execute("UPDATE alerts SET resolved = 1 WHERE id = ?", (alert_id,))
        db.commit()
        if cur.rowcount == 0:
            return jsonify({"error": "Alert not found."}), 404
        return jsonify({"resolved": alert_id})

    # --- Crop Recommendation ---

    @app.route("/api/recommendations", methods=["GET", "POST"])
    @login_required
    def api_recommendations():
        db = get_db()
        if request.method == "GET":
            soil = db.execute(
                "SELECT * FROM soil_readings ORDER BY recorded_at DESC, id DESC LIMIT 1"
            ).fetchone()
            climate = db.execute(
                "SELECT * FROM climate_readings ORDER BY recorded_at DESC, id DESC LIMIT 1"
            ).fetchone()
            return jsonify(
                {
                    "sensor_defaults": {
                        "nitrogen": soil["nitrogen"] if soil else 75,
                        "phosphorus": soil["phosphorus"] if soil else 45,
                        "potassium": soil["potassium"] if soil else 48,
                        "ph": soil["ph"] if soil else 6.5,
                        "moisture": soil["moisture"] if soil else 50,
                        "temperature": climate["temperature"] if climate else 27,
                        "humidity": climate["humidity"] if climate else 65,
                    }
                }
            )

        data = request.get_json(silent=True) or {}
        field_bounds = {
            "nitrogen": (0.0, 300.0),
            "phosphorus": (0.0, 300.0),
            "potassium": (0.0, 300.0),
            "ph": (0.0, 14.0),
            "temperature": (-20.0, 60.0),
            "humidity": (0.0, 100.0),
            "moisture": (0.0, 100.0),
        }
        inputs = {}
        try:
            for field, (low, high) in field_bounds.items():
                if field not in data or data[field] == "":
                    return jsonify({"error": f"Missing input parameter: {field}"}), 400
                inputs[field] = _parse_finite_float(data[field], field.capitalize(), low, high)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

        profiles = [dict(r) for r in db.execute("SELECT * FROM crop_profiles").fetchall()]
        ranked = recommend_crops(profiles, inputs, top_n=5)
        return jsonify({"inputs": inputs, "recommendations": ranked})

    # ------------------------------------------------------------------
    # Error Handlers
    # ------------------------------------------------------------------

    @app.errorhandler(404)
    def not_found(error):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Endpoint not found."}), 404
        return render_template("error.html", code=404, message="The requested page could not be found."), 404

    @app.errorhandler(500)
    def server_error(error):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Internal server error."}), 500
        return render_template("error.html", code=500, message="An unexpected server error occurred."), 500

    return app


app = create_app()


if __name__ == "__main__":
    app.run(host=app.config["HOST"], port=app.config["PORT"], debug=app.config["DEBUG"])
