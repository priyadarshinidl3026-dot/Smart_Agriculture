import os
import sqlite3
from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash


def get_db_connection(db_path: str) -> sqlite3.Connection:
    """Open a SQLite connection with row dict access, directory safety, WAL mode, and foreign keys."""
    db_dir = os.path.dirname(db_path)
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)
    conn = sqlite3.connect(db_path, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn


def init_db(db_path: str, admin_username: str = "admin", admin_password: str = "admin123", admin_name: str = "Farm Administrator") -> None:
    """Create database schema if missing and seed initial realistic data."""
    conn = get_db_connection(db_path)
    try:
        cur = conn.cursor()
        cur.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                full_name TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'admin',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS crops (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                variety TEXT NOT NULL DEFAULT '',
                field_zone TEXT NOT NULL DEFAULT 'Zone A',
                area_acres REAL NOT NULL DEFAULT 1.0,
                planted_date TEXT NOT NULL,
                growth_stage TEXT NOT NULL DEFAULT 'Vegetative',
                target_moisture_min REAL NOT NULL DEFAULT 40.0,
                target_moisture_max REAL NOT NULL DEFAULT 70.0,
                status TEXT NOT NULL DEFAULT 'Healthy',
                notes TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS soil_readings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                zone TEXT NOT NULL DEFAULT 'Zone A',
                moisture REAL NOT NULL,
                ph REAL NOT NULL,
                nitrogen REAL NOT NULL,
                phosphorus REAL NOT NULL,
                potassium REAL NOT NULL,
                ec REAL NOT NULL DEFAULT 1.2,
                accuracy_score REAL NOT NULL DEFAULT 100.0,
                is_anomaly INTEGER NOT NULL DEFAULT 0,
                validation_note TEXT NOT NULL DEFAULT 'Valid',
                recorded_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS climate_readings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                zone TEXT NOT NULL DEFAULT 'Main Weather Station',
                temperature REAL NOT NULL,
                humidity REAL NOT NULL,
                rainfall_probability REAL NOT NULL DEFAULT 15.0,
                wind_speed REAL NOT NULL DEFAULT 8.5,
                condition TEXT NOT NULL DEFAULT 'Clear',
                recorded_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS irrigation_settings (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                pump_status TEXT NOT NULL DEFAULT 'OFF',
                mode TEXT NOT NULL DEFAULT 'AUTO',
                moisture_threshold REAL NOT NULL DEFAULT 38.0,
                rain_cutoff_probability REAL NOT NULL DEFAULT 60.0,
                flow_rate_lpm REAL NOT NULL DEFAULT 25.0,
                default_duration_min INTEGER NOT NULL DEFAULT 20,
                active_zone TEXT NOT NULL DEFAULT 'Zone A',
                last_updated TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS irrigation_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                zone TEXT NOT NULL DEFAULT 'Zone A',
                action TEXT NOT NULL,
                trigger_type TEXT NOT NULL DEFAULT 'MANUAL',
                duration_min INTEGER NOT NULL DEFAULT 0,
                water_used_liters REAL NOT NULL DEFAULT 0.0,
                moisture_before REAL,
                moisture_after REAL,
                reason TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS crop_profiles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                crop_name TEXT UNIQUE NOT NULL,
                season TEXT NOT NULL,
                n_min REAL NOT NULL,
                n_max REAL NOT NULL,
                p_min REAL NOT NULL,
                p_max REAL NOT NULL,
                k_min REAL NOT NULL,
                k_max REAL NOT NULL,
                ph_min REAL NOT NULL,
                ph_max REAL NOT NULL,
                temp_min REAL NOT NULL,
                temp_max REAL NOT NULL,
                humidity_min REAL NOT NULL,
                humidity_max REAL NOT NULL,
                moisture_min REAL NOT NULL,
                moisture_max REAL NOT NULL,
                water_need TEXT NOT NULL,
                description TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT NOT NULL,
                severity TEXT NOT NULL,
                message TEXT NOT NULL,
                resolved INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );
            """
        )

        # Ensure default admin user exists
        existing_admin = cur.execute(
            "SELECT id FROM users WHERE username = ?", (admin_username,)
        ).fetchone()
        if not existing_admin:
            if not admin_password:
                raise ValueError("ADMIN_PASSWORD environment variable must be set to initialize the admin user.")
            cur.execute(
                "INSERT INTO users (username, password_hash, full_name, role) VALUES (?, ?, ?, ?)",
                (admin_username, generate_password_hash(admin_password), admin_name, "admin"),
            )

        # Seed crops if empty
        crop_count = cur.execute("SELECT COUNT(*) FROM crops").fetchone()[0]
        if crop_count == 0:
            now_date = datetime.now()
            crops_seed = [
                ("Rice", "IR-64", "Zone A", 3.5, (now_date - timedelta(days=45)).strftime("%Y-%m-%d"), "Vegetative", 55.0, 80.0, "Healthy", "Paddy plot with high moisture requirement"),
                ("Tomato", "Roma VF", "Zone B", 1.8, (now_date - timedelta(days=30)).strftime("%Y-%m-%d"), "Flowering", 42.0, 68.0, "Healthy", "Drip irrigation line active"),
                ("Maize", "Hybrid NK-40", "Zone C", 4.2, (now_date - timedelta(days=60)).strftime("%Y-%m-%d"), "Grain Filling", 38.0, 65.0, "Needs Attention", "Monitor afternoon moisture dip"),
                ("Wheat", "HD-2967", "Zone D", 5.0, (now_date - timedelta(days=20)).strftime("%Y-%m-%d"), "Tillering", 35.0, 60.0, "Healthy", "Balanced NPK basal dose applied"),
            ]
            cur.executemany(
                """
                INSERT INTO crops (name, variety, field_zone, area_acres, planted_date, growth_stage, target_moisture_min, target_moisture_max, status, notes)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                crops_seed,
            )

        # Seed soil readings if empty
        soil_count = cur.execute("SELECT COUNT(*) FROM soil_readings").fetchone()[0]
        if soil_count == 0:
            base_time = datetime.now() - timedelta(hours=14)
            soil_seed = [
                ("Zone A", 58.4, 6.5, 82.0, 44.0, 48.0, 1.15, 98.0, 0, "Valid"),
                ("Zone B", 44.2, 6.3, 68.0, 52.0, 56.0, 1.28, 97.0, 0, "Valid"),
                ("Zone C", 36.5, 6.7, 59.0, 39.0, 42.0, 1.10, 96.0, 0, "Valid"),
                ("Zone A", 55.8, 6.4, 80.0, 43.0, 47.0, 1.18, 99.0, 0, "Valid"),
                ("Zone B", 42.1, 6.4, 66.0, 50.0, 54.0, 1.24, 98.0, 0, "Valid"),
                ("Zone C", 34.8, 6.8, 57.0, 38.0, 41.0, 1.08, 95.0, 0, "Valid"),
                ("Zone A", 53.2, 6.5, 79.0, 45.0, 49.0, 1.20, 99.0, 0, "Valid"),
                ("Zone B", 46.7, 6.4, 71.0, 51.0, 55.0, 1.25, 98.0, 0, "Valid"),
            ]
            for idx, row in enumerate(soil_seed):
                ts = (base_time + timedelta(hours=idx * 2)).strftime("%Y-%m-%d %H:%M:%S")
                cur.execute(
                    """
                    INSERT INTO soil_readings
                    (zone, moisture, ph, nitrogen, phosphorus, potassium, ec, accuracy_score, is_anomaly, validation_note, recorded_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (*row, ts),
                )

        # Seed climate readings if empty
        climate_count = cur.execute("SELECT COUNT(*) FROM climate_readings").fetchone()[0]
        if climate_count == 0:
            base_time = datetime.now() - timedelta(hours=14)
            climate_seed = [
                ("Main Weather Station", 24.5, 72.0, 20.0, 6.2, "Partly Cloudy"),
                ("Main Weather Station", 26.2, 68.0, 18.0, 7.1, "Clear"),
                ("Main Weather Station", 28.8, 61.0, 12.0, 8.4, "Sunny"),
                ("Main Weather Station", 30.4, 56.0, 10.0, 9.8, "Warm & Dry"),
                ("Main Weather Station", 29.1, 59.0, 15.0, 8.0, "Sunny"),
                ("Main Weather Station", 27.3, 64.0, 22.0, 7.5, "Partly Cloudy"),
                ("Main Weather Station", 25.8, 69.0, 25.0, 6.8, "Mild Breeze"),
                ("Main Weather Station", 26.9, 65.0, 18.0, 7.2, "Clear"),
            ]
            for idx, row in enumerate(climate_seed):
                ts = (base_time + timedelta(hours=idx * 2)).strftime("%Y-%m-%d %H:%M:%S")
                cur.execute(
                    """
                    INSERT INTO climate_readings
                    (zone, temperature, humidity, rainfall_probability, wind_speed, condition, recorded_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (*row, ts),
                )

        # Seed irrigation settings
        settings_exists = cur.execute("SELECT id FROM irrigation_settings WHERE id = 1").fetchone()
        if not settings_exists:
            cur.execute(
                """
                INSERT INTO irrigation_settings
                (id, pump_status, mode, moisture_threshold, rain_cutoff_probability, flow_rate_lpm, default_duration_min, active_zone, last_updated)
                VALUES (1, 'OFF', 'AUTO', 38.0, 60.0, 25.0, 20, 'Zone C', ?)
                """,
                (datetime.now().strftime("%Y-%m-%d %H:%M:%S"),),
            )

        # Seed irrigation logs
        log_count = cur.execute("SELECT COUNT(*) FROM irrigation_logs").fetchone()[0]
        if log_count == 0:
            base_time = datetime.now() - timedelta(days=3)
            logs_seed = [
                ("Zone A", "PUMP_ON", "AUTO", 20, 500.0, 35.2, 54.0, "Soil moisture below 38% threshold and low rain risk"),
                ("Zone B", "PUMP_ON", "MANUAL", 15, 375.0, 39.0, 48.5, "Scheduled drip top-up during flowering"),
                ("Zone C", "PUMP_ON", "AUTO", 25, 625.0, 33.4, 51.0, "Auto irrigation triggered by moisture drop"),
                ("Zone B", "PUMP_OFF", "AUTO", 0, 0.0, 48.5, 48.5, "Target soil moisture reached"),
            ]
            for idx, row in enumerate(logs_seed):
                ts = (base_time + timedelta(hours=idx * 16)).strftime("%Y-%m-%d %H:%M:%S")
                cur.execute(
                    """
                    INSERT INTO irrigation_logs
                    (zone, action, trigger_type, duration_min, water_used_liters, moisture_before, moisture_after, reason, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (*row, ts),
                )

        # Seed crop recommendation profiles
        profile_count = cur.execute("SELECT COUNT(*) FROM crop_profiles").fetchone()[0]
        if profile_count == 0:
            profiles = [
                ("Rice", "Kharif / Monsoon", 70, 110, 35, 60, 35, 55, 5.5, 7.0, 22, 32, 70, 90, 55, 85, "High", "Thrives in warm, humid conditions with moisture-retentive clay or loamy soils."),
                ("Wheat", "Rabi / Winter", 60, 100, 30, 55, 30, 50, 6.0, 7.5, 14, 25, 45, 70, 35, 60, "Moderate", "Cool-season cereal preferring well-drained loam and moderate moisture."),
                ("Maize", "Kharif / Summer", 60, 100, 35, 60, 30, 55, 5.8, 7.2, 20, 32, 50, 75, 40, 65, "Moderate", "Versatile grain crop sensitive to waterlogging but needs steady moisture at grain fill."),
                ("Tomato", "Year-round", 55, 95, 40, 70, 45, 75, 6.0, 6.8, 18, 29, 50, 75, 42, 68, "Moderate", "High-value vegetable favoring balanced potassium and consistent drip irrigation."),
                ("Cotton", "Kharif", 70, 120, 35, 60, 40, 65, 6.0, 8.0, 24, 36, 45, 70, 35, 58, "Moderate-Low", "Warm-climate fiber crop tolerant of dry spells once established."),
                ("Sugarcane", "Annual", 90, 140, 45, 75, 50, 80, 6.0, 7.8, 22, 35, 60, 85, 50, 78, "High", "Long-duration tropical crop requiring rich nitrogen and dependable irrigation."),
                ("Chickpea", "Rabi / Winter", 20, 45, 35, 60, 25, 45, 6.0, 7.5, 15, 26, 35, 60, 28, 48, "Low", "Drought-resilient legume that fixes atmospheric nitrogen and dislikes excess water."),
                ("Potato", "Rabi / Cool", 70, 110, 45, 75, 60, 90, 5.2, 6.5, 15, 24, 55, 80, 45, 70, "Moderate-High", "Cool-weather tuber requiring potassium-rich loose loam and steady soil moisture."),
                ("Groundnut", "Kharif / Summer", 25, 50, 40, 65, 35, 55, 6.0, 7.0, 22, 33, 50, 72, 35, 58, "Moderate-Low", "Oilseed legume suited to sandy loam soils and warm temperatures."),
                ("Banana", "Perennial", 95, 145, 40, 70, 75, 120, 5.8, 7.2, 24, 34, 65, 90, 55, 80, "High", "Tropical fruit crop needing high potassium, warmth, and consistent moisture."),
            ]
            cur.executemany(
                """
                INSERT INTO crop_profiles
                (crop_name, season, n_min, n_max, p_min, p_max, k_min, k_max, ph_min, ph_max,
                 temp_min, temp_max, humidity_min, humidity_max, moisture_min, moisture_max, water_need, description)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                profiles,
            )

        # Seed initial alerts
        alert_count = cur.execute("SELECT COUNT(*) FROM alerts").fetchone()[0]
        if alert_count == 0:
            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            cur.executemany(
                "INSERT INTO alerts (category, severity, message, resolved, created_at) VALUES (?, ?, ?, ?, ?)",
                [
                    ("Soil", "warning", "Zone C soil moisture dropped to 34.8% (below 38% auto-threshold).", 0, now_str),
                    ("Climate", "info", "Afternoon temperature peaked at 30.4°C with 56% relative humidity.", 0, now_str),
                ],
            )

        conn.commit()
    finally:
        conn.close()
