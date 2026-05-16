from datetime import datetime
from flask import Flask, request, jsonify, send_from_directory, session, redirect
from flask_cors import CORS
from werkzeug.security import check_password_hash
import os
from dotenv import load_dotenv
from groq import Groq
import base64
from Crypto.Cipher import AES
from Crypto.Util.Padding import unpad
import json

load_dotenv()

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
ENCRYPTION_KEY = os.getenv("ENCRYPTION_KEY", "").encode()
API_KEY = os.getenv("DEVICE_API_KEY")
FLASK_SECRET_KEY = os.getenv("FLASK_SECRET_KEY")

if len(ENCRYPTION_KEY) != 32:
    raise ValueError("ENCRYPTION_KEY must be exactly 32 characters for AES-256.")

groq_client = Groq(api_key=GROQ_API_KEY) if GROQ_API_KEY else None

app = Flask(__name__, static_folder="../frontend", static_url_path="")
app.secret_key = FLASK_SECRET_KEY
CORS(app)


from database import (
    initialize_database,
    get_user_by_username,
    get_settings,
    update_settings,
    insert_sensor_reading,
    insert_event,
    get_latest_reading,
    get_recent_readings,
    get_recent_events,
    get_all_readings
)

app = Flask(__name__, static_folder="../frontend", static_url_path="")
app.secret_key = "change_this_secret_key"
CORS(app)

API_KEY = "iot_project_secret_key"
initialize_database()


def decrypt_sensor_payload(encrypted_data):
    iv = base64.b64decode(encrypted_data["iv"])
    ciphertext = base64.b64decode(encrypted_data["payload"])

    cipher = AES.new(ENCRYPTION_KEY, AES.MODE_CBC, iv)
    decrypted = unpad(cipher.decrypt(ciphertext), AES.block_size)

    return json.loads(decrypted.decode("utf-8"))

def is_logged_in():
    return "username" in session


def is_admin():
    return session.get("role") == "admin"


def is_authorized_request():
    return request.headers.get("X-API-KEY") == API_KEY


def classify_temperature(temp, settings):
    if temp >= settings["danger_temp"]:
        return "Danger"
    if temp >= settings["warning_temp"]:
        return "Warning"
    return "Safe"


def classify_air_quality(value, settings):
    if value >= settings["mq135_danger"]:
        return "Poor"
    if value >= settings["mq135_warning"]:
        return "Moderate"
    return "Good"


def classify_gas_leak(value, settings):
    if value >= settings["gas_danger"]:
        return "Gas Leak Danger"
    if value >= settings["gas_warning"]:
        return "Gas Leak Warning"
    return "No Gas Leak"


@app.route("/")
def root():
    if not is_logged_in():
        return redirect("/login.html")
    return send_from_directory("../frontend", "index.html")


@app.route("/admin")
def admin_page():
    if not is_logged_in():
        return redirect("/login.html")
    if not is_admin():
        return redirect("/")
    return send_from_directory("../frontend", "admin.html")


@app.route("/login.html")
def login_page():
    return send_from_directory("../frontend", "login.html")


@app.route("/<path:path>")
def static_files(path):
    return send_from_directory("../frontend", path)


@app.route("/api/login", methods=["POST"])
def login():
    data = request.get_json()
    user = get_user_by_username(data.get("username", ""))

    if not user or not check_password_hash(user["password_hash"], data.get("password", "")):
        return jsonify({"error": "Invalid username or password"}), 401

    session["username"] = user["username"]
    session["role"] = user["role"]

    return jsonify({
        "message": "Login successful",
        "username": user["username"],
        "role": user["role"]
    })


@app.route("/api/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"message": "Logged out"})


@app.route("/api/me", methods=["GET"])
def me():
    if not is_logged_in():
        return jsonify({"logged_in": False}), 401

    return jsonify({
        "logged_in": True,
        "username": session["username"],
        "role": session["role"]
    })

@app.route("/api/sensor-data", methods=["POST"])
def receive_sensor_data():
    if not is_authorized_request():
        return jsonify({"error": "Unauthorized device"}), 401

    # data = request.get_json()
    incoming_data = request.get_json()

    try:
        if "iv" in incoming_data and "payload" in incoming_data:
            data = decrypt_sensor_payload(incoming_data)
        else:
            print("Plain JSON received. Encryption not applied.")
            data = incoming_data
    except Exception as e:
        print("Payload decryption failed:", e)
        return jsonify({"error": "Invalid encrypted payload"}), 400
    settings = get_settings()
    mode = settings["mode"]

    temperature = float(data.get("temperature", 0))
    humidity = float(data.get("humidity", 0))
    motion = int(data.get("motion", 0))
    mq135 = int(data.get("mq135", 0))
    mq_gas = int(data.get("mq_gas", 0))

    temperature_status = classify_temperature(temperature, settings)

    # Air quality is always calculated and shown, regardless of mode.
    air_quality_status = classify_air_quality(mq135, settings)

    # Gas leakage is also checked regardless of mode.
    gas_status = classify_gas_leak(mq_gas)

    safety_status = "Safe"

    # ---------------- Gas Leakage Override ----------------
    # If gas leakage is detected in any mode, cabin status becomes Danger.
    if gas_status == "Gas Leak Detected":
        safety_status = "Danger"

        insert_event(
            "Gas Leakage",
            "Gas leakage detected inside the car cabin.",
            "Danger",
            mode
        )

    # ---------------- Driving Mode Logic ----------------
    # In driving mode, status depends on temperature and air quality.
    if mode == "driving" and safety_status != "Danger":
        safety_status = get_higher_status(safety_status, temperature_status)

        if air_quality_status == "Poor":
            safety_status = get_higher_status(safety_status, "Danger")
        elif air_quality_status == "Moderate":
            safety_status = get_higher_status(safety_status, "Warning")

        if temperature_status == "Danger":
            insert_event(
                "Heat Alert",
                "Cabin temperature reached dangerous level during driving mode.",
                "Danger",
                mode
            )
        elif temperature_status == "Warning":
            insert_event(
                "Temperature Warning",
                "Cabin temperature is above safe level during driving mode.",
                "Warning",
                mode
            )

        if air_quality_status == "Poor":
            insert_event(
                "Poor Air Quality",
                "Poor cabin air quality detected during driving mode.",
                "Danger",
                mode
            )
        elif air_quality_status == "Moderate":
            insert_event(
                "Moderate Air Quality",
                "Moderate cabin air quality detected during driving mode.",
                "Warning",
                mode
            )

    # ---------------- Parking Mode Logic ----------------
    # In parking mode, temperature affects cabin status only when motion is detected.
    if mode == "parking" and safety_status != "Danger":
        if motion == 1:
            insert_event(
                "Motion Detected",
                "Motion or presence detected inside the car during parking mode.",
                "Warning",
                mode
            )

            safety_status = get_higher_status(safety_status, temperature_status)

            if temperature_status == "Danger":
                insert_event(
                    "Critical Parking Alert",
                    "Dangerous temperature detected while motion/presence is detected.",
                    "Danger",
                    mode
                )
            elif temperature_status == "Warning":
                insert_event(
                    "Parking Heat Warning",
                    "High temperature detected while motion/presence is detected.",
                    "Warning",
                    mode
                )
        else:
            safety_status = "Safe"

    reading = {
        "temperature": temperature,
        "humidity": humidity,
        "motion": motion,
        "mq135": mq135,
        "mq_gas": mq_gas,
        "mode": mode,
        "safety_status": safety_status,
        "air_quality_status": air_quality_status,
        "gas_status": gas_status,
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }

    insert_sensor_reading(reading)

    return jsonify({
        "message": "Data received successfully",
        "mode": mode,
        "motion": motion,
        "temperature_status": temperature_status,
        "safety_status": safety_status,
        "air_quality_status": air_quality_status,
        "gas_status": gas_status
    })

@app.route("/api/latest")
def latest():
    return jsonify(get_latest_reading())


@app.route("/api/readings")
def readings():
    return jsonify(get_recent_readings())


@app.route("/api/events")
def events():
    return jsonify(get_recent_events())


@app.route("/api/settings", methods=["GET"])
def settings():
    return jsonify(get_settings())

GAS_LEAK_THRESHOLD = 2300

def classify_gas_leak(value):
    if value >= GAS_LEAK_THRESHOLD:
        return "Gas Leak Detected"
    return "No Gas Leak"


def get_higher_status(current, new):
    priority = {
        "Safe": 0,
        "Warning": 1,
        "Danger": 2
    }

    return new if priority[new] > priority[current] else current

@app.route("/api/settings", methods=["POST"])
def save_settings():
    if not is_logged_in():
        return jsonify({"error": "Login required"}), 401

    data = request.get_json()

    warning_temp = float(data["warning_temp"])
    danger_temp = float(data["danger_temp"])
    mq135_warning = int(data["mq135_warning"])
    mq135_danger = int(data["mq135_danger"])

    if danger_temp <= warning_temp:
        return jsonify({
            "error": "Danger temperature must be greater than warning temperature."
        }), 400

    if mq135_danger <= mq135_warning:
        return jsonify({
            "error": "MQ135 danger threshold must be greater than warning threshold."
        }), 400

    update_settings(data)
    return jsonify({"message": "Settings updated successfully"})

@app.route("/api/admin/readings")
def admin_readings():
    if not is_logged_in() or not is_admin():
        return jsonify({"error": "Admin access required"}), 403

    return jsonify(get_all_readings())


@app.route("/api/admin/events")
def admin_events():
    if not is_logged_in() or not is_admin():
        return jsonify({"error": "Admin access required"}), 403

    return jsonify(get_recent_events(100))

@app.route("/api/chat", methods=["POST"])
def chat():
    if not is_logged_in():
        return jsonify({"error": "Login required"}), 401

    if not groq_client:
        return jsonify({
            "error": "Groq API key is missing. Please set GROQ_API_KEY in your .env file."
        }), 500

    data = request.get_json()
    user_question = data.get("message", "").strip()

    if not user_question:
        return jsonify({"error": "Message cannot be empty."}), 400

    latest = get_latest_reading()
    recent_events = get_recent_events(8)
    settings = get_settings()

    context = {
        "latest_sensor_reading": latest,
        "recent_events": recent_events,
        "current_settings": settings
    }

    system_prompt = f"""
You are an AI Safety Assistant for an IoT project called Smart Car Cabin Safety Monitor.

The system monitors:
- Temperature and humidity using DHT11
- Motion/presence using PIR sensor
- Air quality using MQ135
- Gas leakage using MQ2
- Cabin status: Safe, Warning, or Danger
- Modes: driving and parking

Current project logic:
1. Gas leakage works in all modes. If gas leakage is detected, cabin status becomes Danger.
2. In driving mode, cabin status depends on temperature and air quality. Motion is ignored.
3. In parking mode, cabin status depends on temperature and motion. Temperature affects status only if motion is detected.
4. MQ135 gives a raw analog air-quality value, not exact AQI or exact gas concentration.
5. MQ2 detects possible combustible gas/smoke leakage but cannot identify the exact gas type.

Use the provided system data to answer questions clearly and briefly.
Do not claim medical, legal, or guaranteed safety conclusions.
If asked what to do during gas leakage or danger status, recommend immediate safe action such as leaving the vehicle area, ventilating if safe, and checking the source.
Here is the latest system context:
{context}
"""

    try:
        response = groq_client.chat.completions.create(
            model="llama-3.1-8b-instant",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_question}
            ],
            temperature=0.3,
            max_tokens=400
        )

        answer = response.choices[0].message.content

        return jsonify({"reply": answer})

    except Exception as e:
        return jsonify({"error": str(e)}), 500

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5001, debug=True)


