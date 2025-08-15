from flask import Flask, request, make_response, jsonify, render_template
import qrcode  # pip install qrcode[pil]
import io
from pg8000 import connect  # pip install pg8000
import cv2  # pip install opencv-python
import numpy as np
from PIL import Image
from flask_cors import CORS  # Enable CORS
from werkzeug.security import generate_password_hash, check_password_hash
import jwt  # pip install PyJWT
import datetime

app = Flask(__name__)
CORS(app)  # Enable CORS for the app

SECRET_KEY = 'This is a secret key for jwt creation and validation'

# Database connection configuration
DB_HOST = 'localhost'
DB_NAME = 'postgres'
DB_USER = 'postgres'
DB_PASSWORD = 'gowthami'


# Function to get a database connection
def get_db_connection():
    try:
        connection = connect(
            host=DB_HOST,
            database=DB_NAME,
            user=DB_USER,
            password=DB_PASSWORD
        )
        return connection
    except Exception as e:
        print(f"Database connection error: {e}")
        return None


# Create the 'users' table if it doesn't exist
def create_users_table_if_not_exists():
    connection = get_db_connection()
    cursor = connection.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id SERIAL PRIMARY KEY,
            username TEXT NOT NULL UNIQUE,
            email TEXT NOT NULL UNIQUE,
            password TEXT NOT NULL
        );
    """)
    connection.commit()
    cursor.close()
    connection.close()


# Create the 'codes' table if it doesn't exist
def create_code_table_if_not_exists():
    connection = get_db_connection()
    cursor = connection.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS codes (
            id SERIAL PRIMARY KEY,
            content TEXT NOT NULL,
            username TEXT NOT NULL
        );
    """)
    connection.commit()
    cursor.close()
    connection.close()


# Initialize the tables
create_users_table_if_not_exists()

create_code_table_if_not_exists()


@app.route('/register', methods=['POST'])
def register():
    username = request.json.get('username')
    email = request.json.get('email')
    password = request.json.get('password')

    if not username or not email or not password:
        return jsonify({"error": "Username, email, and password are required"}), 400

    hashed_password = generate_password_hash(password)
    connection = get_db_connection()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            INSERT INTO users (username, email, password) 
            VALUES (%s, %s, %s);
        """, (username, email, hashed_password))
        connection.commit()
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        cursor.close()
        connection.close()

    return jsonify({"message": "User registered successfully."}), 201


@app.route('/signin', methods=['POST'])
def signin():
    username = request.json.get('username')
    password = request.json.get('password')

    if not username or not password:
        return jsonify({"error": "Username and password are required"}), 400

    connection = get_db_connection()
    cursor = connection.cursor()
    cursor.execute("SELECT password FROM users WHERE username = %s;", (username,))
    user = cursor.fetchone()
    cursor.close()
    connection.close()

    if not user or not check_password_hash(user[0], password):
        return jsonify({"error": "Invalid credentials"}), 401

    expiration_time = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=1)
    token=jwt.encode(
        {'username': username, 'exp': expiration_time},
        SECRET_KEY,
        algorithm='HS256'
    )

    return jsonify({"message": "Signin successful", "token": token})


@app.route('/generate/qr', methods=['POST'])
def qr_code():
    content = request.json.get('content')
    token = request.headers.get('Authorization')

    if not content or not token:
        return jsonify({"error": "Content and token are required"}), 401

    try:
        decoded_token = jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
        username = decoded_token['username']
    except jwt.ExpiredSignatureError:
        return jsonify({"error": "Token has expired"}), 401
    except jwt.InvalidTokenError:
        return jsonify({"error": "Invalid token"}), 401

    img = qrcode.make(content)
    buffer = io.BytesIO()
    img.save(buffer, format='PNG')
    buffer.seek(0)

    connection = get_db_connection()
    cursor = connection.cursor()
    cursor.execute(
        "INSERT INTO codes (content, username) VALUES (%s, %s);",
        (content, username)
    )
    connection.commit()
    cursor.close()
    connection.close()

    response = make_response(buffer.getvalue())
    response.headers.set('Content-Type', 'image/png')
    return response


@app.route('/read/qr', methods=['POST'])
def read_qr():
    if 'file' not in request.files:
        return jsonify({"error": "No file part"}), 401

    file = request.files['file']
    if file.filename == '':
        return jsonify({"error": "No selected file"}), 401

    try:
        img = Image.open(file.stream).convert("RGB")
        img = np.array(img)
        gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
        detector = cv2.QRCodeDetector()
        data, pts, qr_code = detector.detectAndDecode(gray)

        if data:
            return jsonify({"qr_data": data})
        else:
            return jsonify({"error": "No QR Code found in the image"}), 404

    except Exception as e:
        print(f"Error reading QR code: {e}")
        return jsonify({"error": "An error occurred while processing the QR code"}), 500

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/generate')
def generate_page():
    return render_template('generate.html')

@app.route('/read')
def read_page():
    return render_template('read.html')

@app.route('/register')
def register_page():
    return render_template('register.html')

@app.route('/home')
def home_page():
    return render_template('home.html')

@app.route('/signin')
def signin_page():
    return render_template('signin.html')

if __name__ == '__main__':
    app.run(host='0.0.0.0',debug=True)
