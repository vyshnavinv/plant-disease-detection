from flask import Flask, render_template, request, jsonify
import os
import google.generativeai as genai
from werkzeug.utils import secure_filename
import logging
import base64
import json

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Initialize Flask app
app = Flask(__name__)

# Configure upload settings
UPLOAD_FOLDER = 'static/uploads'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'webp'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max upload

# Configure Gemini API
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
genai.configure(api_key=GEMINI_API_KEY)

# Ensure upload directory exists
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

@app.route('/')
def index():
    return render_template('index.html')
@app.route('/api/list-models')
def list_models():
    """List available Gemini models"""
    try:
        models = genai.list_models()
        available_models = [model.name for model in models]
        return jsonify({"status": "success", "models": available_models})
    except Exception as e:
        logger.error(f"Error listing models: {str(e)}")
        return jsonify({"status": "error", "message": f"Error listing models: {str(e)}"})
    
@app.route('/api/test')
def api_test():
    """Simple endpoint to verify API functionality"""
    try:
        # Also test the Gemini API connection
        model = genai.GenerativeModel('gemini-3.1-flash-lite')
        response = model.generate_content("Hello")
        
        if response:
            return jsonify({"status": "success", "message": "API is working correctly with Gemini"})
        else:
            return jsonify({"status": "error", "message": "Failed to connect to Gemini API"})
    except Exception as e:
        logger.error(f"Error testing Gemini API: {str(e)}")
        return jsonify({"status": "error", "message": f"API error: {str(e)}"})

def analyze_plant_image(image_path):
    """Use Gemini to analyze a plant image and detect diseases"""
    try:
        # Load the image
        with open(image_path, 'rb') as f:
            image_bytes = f.read()
        
        # Create a Gemini model instance
        model = genai.GenerativeModel('gemini-3.1-flash-lite')
        
        # Create a more detailed prompt with structured output instructions
        prompt = """
        Analyze this plant leaf image in detail and identify:
        1. The plant species (scientific and common name)
        2. Any visible diseases or deficiencies
        3. A detailed description of the condition
        4. Detailed treatment recommendations including:
           - Organic remedies and pesticides
           - Inorganic/chemical remedies and pesticides
           - Step-by-step treatment process
           - Preventive measures for future
        
        Format your response as a JSON object with the following keys:
        - plant_name: The scientific and common name of the plant
        - disease: Name of the disease or "Healthy" if no disease is detected
        - description: Detailed description of the disease or condition
        - organic_remedies: List of organic remedies and pesticides with application instructions
        - chemical_remedies: List of chemical remedies and pesticides with application instructions
        - treatment_steps: Step-by-step treatment process in detail
        - prevention: Measures to prevent future occurrences
        
        Only respond with valid JSON. Do not include any other text.
        """
        
        # Generate content with the image
        response = model.generate_content([prompt, {"mime_type": "image/jpeg", "data": image_bytes}])
        
        # Extract JSON from response
        try:
            result_text = response.text
            # Clean up response if needed to ensure it's valid JSON
            if result_text.startswith("```json"):
                result_text = result_text.split("```json")[1].split("```")[0].strip()
            elif result_text.startswith("```"):
                result_text = result_text.split("```")[1].split("```")[0].strip()
            
            analysis = json.loads(result_text)
            logger.info(f"Successfully analyzed image: {analysis}")
            return analysis
            
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse JSON from Gemini response: {str(e)}")
            logger.error(f"Raw response: {response.text}")
            return {
                "plant_name": "Unknown",
                "disease": "Analysis Error",
                "description": f"Failed to parse results: {str(e)}. Please try another image."
            }
            
    except Exception as e:
        logger.error(f"Error analyzing image with Gemini: {str(e)}")
        return {
            "plant_name": "Error",
            "disease": "Analysis Failed",
            "description": f"Error during analysis: {str(e)}"
        }
    
@app.route('/api/upload', methods=['POST'])
def upload_file():
    """Handle file upload and analyze plant image"""
    logger.info("Upload endpoint called")
   
    # Check if the post request has the file part
    if 'file' not in request.files:
        logger.warning("No file part in the request")
        return jsonify({"status": "error", "message": "No file part"})
   
    file = request.files['file']
   
    # If user does not select file
    if file.filename == '':
        logger.warning("No selected file")
        return jsonify({"status": "error", "message": "No selected file"})
   
    if file and allowed_file(file.filename):
        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(filepath)
        logger.info(f"File saved successfully at {filepath}")
        
        # Get relative path for frontend display
        relative_path = os.path.join('uploads', filename)
        
        try:
            # Analyze the image using Gemini
            analysis_result = analyze_plant_image(filepath)
            
            return jsonify({
                "status": "success",
                "message": "File uploaded and analyzed successfully",
                "filepath": relative_path,
                "analysis": analysis_result
            })
            
        except Exception as e:
            logger.error(f"Error during image analysis: {str(e)}")
            return jsonify({
                "status": "error", 
                "message": f"Upload succeeded but analysis failed: {str(e)}",
                "filepath": relative_path
            })
   
    logger.warning("File type not allowed")
    return jsonify({"status": "error", "message": "File type not allowed"})

if __name__ == '__main__':
    logger.info("Starting Plant Disease Detector application on port 8000")
    app.run(debug=True, port=8000)