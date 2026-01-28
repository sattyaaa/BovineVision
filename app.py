from flask import Flask, request, render_template, redirect, url_for, jsonify
import numpy as np
import json
import os
from tensorflow.keras.preprocessing import image
import tensorflow as tf
from werkzeug.utils import secure_filename
import pandas as pd
import csv

# Initialize Flask app
app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = 'static/uploads'
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# Suppress TensorFlow logs
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '2'

# Load class indices mapping
with open('resources/class_indices.json', 'r') as f:
    loaded_mapping = json.load(f)
index_to_breed = {int(k): v for k, v in loaded_mapping.items()}


# 1. Load the CSV into a Pandas DataFrame.
breed_df = pd.read_csv("resources/DB.csv")

# 2. Create a dictionary for quick lookups (keys are lowercase for case-insensitivity).
breed_info_map = {str(row["Breed"]).strip().lower(): row.to_dict() for _, row in breed_df.iterrows()}

# Load trained model
model = tf.keras.models.load_model('resources/cattle_breed_model.h5')


# -------------------- FRONTEND ROUTES --------------------

@app.route('/', methods=['GET'])
def index():
    return render_template('index.html')


@app.route('/upload', methods=['POST'])
def upload():
    if 'file' not in request.files:
        return redirect(url_for('index'))
    file = request.files['file']
    if file.filename == '':
        return redirect(url_for('index'))

    filename = secure_filename(file.filename)
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    file.save(filepath)

    # Takes the first result from the list (which will be "Unidentifiable" or the top breed)
    class_name = predict_breed(filepath)[0]["breed"]
    return render_template('result.html', breed=class_name, filename=filename)

@app.route('/uploads/<filename>')
def uploaded_file(filename):
    return redirect(url_for('static', filename='uploads/' + filename), code=301)

# -------------------- API ROUTES --------------------

@app.route('/api/predict', methods=['POST'])
def api_predict():
    if 'file' not in request.files:
        return jsonify({"error": "No file uploaded"}), 400
    file = request.files['file']
    if file.filename == '':
        return jsonify({"error": "Empty filename"}), 400

    filename = secure_filename(file.filename)
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    file.save(filepath)

    preds = predict_breed(filepath)
    return jsonify({"predictions": preds, "filename": filename})

@app.route('/api/feedback', methods=['POST'])
def api_feedback():
    data = request.get_json(force=True)
    correct_breed = data.get("correct_breed")
    notes = data.get("notes")
    print("Feedback received:", correct_breed, notes)
    return jsonify({"status": "success", "message": "Feedback recorded"})

@app.route("/api/breeds", methods=["GET"])
def api_breeds():
    return jsonify(breed_df.to_dict(orient="records"))

@app.route("/api/breed/<name>", methods=["GET"])
def api_breed(name):
    # Handle the Unidentifiable case for API lookups if passed back
    if name.lower() == "unidentifiable":
        return jsonify({"error": "Cannot lookup info for Unidentifiable breed"}), 404
        
    breed = breed_info_map.get(name.lower())
    if breed:
        return jsonify(breed)
    return jsonify({"error": "Breed not found"}), 404

# -------------------- PREDICTION FUNCTION --------------------

def predict_breed(img_path, top_k=3):
    img = image.load_img(img_path, target_size=(224, 224))
    x = image.img_to_array(img)
    x = x / 255.0
    x = np.expand_dims(x, axis=0)

    preds = model.predict(x)[0]
    
    # Get the index and value of the highest confidence prediction
    top_index = np.argmax(preds)
    max_confidence = float(preds[top_index])

    # Check if the highest confidence is above 90% (0.9)
    if max_confidence > 0.90:
        top_indices = preds.argsort()[-top_k:][::-1]
        results = []
        for i in top_indices:
            results.append({
                "breed": index_to_breed[int(i)],
                "confidence": float(preds[i]) 
            })
        return results
    else:
        # Return Unidentifiable structure if confidence is too low
        return [{
            "breed": "Unidentifiable",
            "confidence": max_confidence
        }]

# -------------------- MAIN --------------------

if __name__ == '__main__':
    app.run(debug=True)