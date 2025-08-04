from flask import Flask, request, jsonify, render_template
import pdfplumber
import re
import os
import json
from dotenv import load_dotenv
from openai import OpenAI  # SDK oficial actualizado

load_dotenv()

app = Flask(__name__)
UPLOAD_FOLDER = 'uploads'
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
MAZOS_PATH = 'mazos.json'

# --------- FUNCIONES PARA MAZOS ---------
def cargar_mazos():
    if os.path.exists(MAZOS_PATH):
        with open(MAZOS_PATH, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {}

def guardar_mazos(data):
    with open(MAZOS_PATH, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/quiz/manual', methods=['POST'])
def quiz_manual():
    file = request.files['pdf']
    filepath = os.path.join(UPLOAD_FOLDER, file.filename)
    file.save(filepath)
    questions = extract_questions(filepath)
    os.remove(filepath)
    return jsonify({"mode": "manual", "questions": questions})

@app.route('/quiz/gpt_pdf', methods=['POST'])
def quiz_gpt_pdf():
    file = request.files['pdf']
    n_questions = int(request.form['n_questions'])
    filepath = os.path.join(UPLOAD_FOLDER, file.filename)
    file.save(filepath)
    text = extract_text_from_pdf(filepath)
    os.remove(filepath)
    quiz = generate_quiz_with_gpt(text, n_questions)
    return jsonify({"mode": "gpt", "questions": quiz})

@app.route('/quiz/gpt_text', methods=['POST'])
def quiz_gpt_text():
    user_text = request.form['user_text']
    n_questions = int(request.form['n_questions'])
    quiz = generate_quiz_with_gpt(user_text, n_questions)
    return jsonify({"mode": "gpt", "questions": quiz})

# --------- ENDPOINTS PARA MAZOS ---------
@app.route('/mazos', methods=['GET'])
def obtener_mazos():
    return jsonify(cargar_mazos())

@app.route('/mazo/guardar', methods=['POST'])
def guardar_en_mazo():
    data = request.json
    mazo = data['mazo']
    pregunta = data['pregunta']
    mazos = cargar_mazos()
    if mazo not in mazos:
        mazos[mazo] = []
    mazos[mazo].append(pregunta)
    guardar_mazos(mazos)
    return jsonify({"ok": True})

# --------- FUNCIONES DE QUIZ ---------
def extract_questions(filepath):
    pattern = r'P\d+:\s*(.*?)\s*A\)\s*(.*?)\s*B\)\s*(.*?)\s*C\)\s*(.*?)\s*D\)\s*(.*?)\s*R\d+:\s*(\w)'
    questions = []
    with pdfplumber.open(filepath) as pdf:
        text = "\n".join(page.extract_text() or '' for page in pdf.pages)
        matches = re.findall(pattern, text, re.DOTALL)
        for i, (q, a, b, c, d, r) in enumerate(matches):
            questions.append({
                "id": i + 1,
                "question": q.strip(),
                "options": [a.strip(), b.strip(), c.strip(), d.strip()],
                "answer": r.strip().upper()
            })
    return questions

def extract_text_from_pdf(filepath):
    with pdfplumber.open(filepath) as pdf:
        text = "\n".join(page.extract_text() or '' for page in pdf.pages)
    return text

def generate_quiz_with_gpt(text, n_questions):
    client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    prompt = f"""
Crea {n_questions} preguntas tipo test (con 4 opciones: A, B, C, D) sobre el siguiente texto. 
Incluye la respuesta correcta (solo la letra), y para cada pregunta una breve explicación de por qué esa opción es correcta, para que el usuario aprenda.

Formato de salida:
P1: [pregunta]
A) ...
B) ...
C) ...
D) ...
R1: [Letra de la respuesta correcta]
E1: [Explicación breve]
---
Texto para crear preguntas:
{text}
"""
    try:
        response = client.chat.completions.create(
            model="gpt-3.5-turbo",
            messages=[
                {"role": "system", "content": "Eres un generador automático de preguntas tipo test para exámenes."},
                {"role": "user", "content": prompt}
            ],
            max_tokens=2048,
            temperature=0.6
        )
        content = response.choices[0].message.content
        return parse_gpt_quiz(content)
    except Exception as e:
        return [{"id": 1, "question": f"Error: {str(e)}", "options": ["-", "-", "-", "-"], "answer": "-", "explanation": "No disponible."}]

def parse_gpt_quiz(gpt_text):
    pattern = r'P\d+:\s*(.*?)\s*A\)\s*(.*?)\s*B\)\s*(.*?)\s*C\)\s*(.*?)\s*D\)\s*(.*?)\s*R\d+:\s*(\w)\s*E\d+:\s*(.*?)(?=\nP\d+:|$)'
    matches = re.findall(pattern, gpt_text, re.DOTALL)
    questions = []
    for i, (q, a, b, c, d, r, exp) in enumerate(matches):
        questions.append({
            "id": i + 1,
            "question": q.strip(),
            "options": [a.strip(), b.strip(), c.strip(), d.strip()],
            "answer": r.strip().upper(),
            "explanation": exp.strip()
        })
    return questions

if __name__ == '__main__':
    app.run(debug=True)
