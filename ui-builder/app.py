from flask import Flask, request, jsonify, send_from_directory
import requests, json, re, base64, os

app = Flask(__name__)

GROQ_KEYS = [
    'os.environ.get('GROQ_API_KEY_2', '')',
    
    'os.environ.get('GROQ_API_KEY_2', '')',
]
GROQ_URL = 'https://api.groq.com/openai/v1/chat/completions'

def call_groq(messages, key_index=0, max_tokens=4000):
    key = GROQ_KEYS[key_index % len(GROQ_KEYS)]
    try:
        resp = requests.post(GROQ_URL, headers={
            'Authorization': f'Bearer {key}',
            'Content-Type': 'application/json'
        }, json={
            'model': 'llama-3.3-70b-versatile',
            'messages': messages,
            'max_tokens': max_tokens,
            'temperature': 0.7
        }, timeout=60)
        print(f"Groq status: {resp.status_code}", flush=True)
        print(f"Groq response: {resp.text[:300]}", flush=True)
        return resp.json()['choices'][0]['message']['content'].strip()
    except Exception as e:
        print(f"GROQ ERROR: {e}", flush=True)
        return None

def extract_code(text, lang='html'):
    # Try to extract from code block
    pattern = rf'```{lang}\s*([\s\S]*?)```'
    match = re.search(pattern, text, re.IGNORECASE)
    if match:
        return match.group(1).strip()
    # Try generic code block
    match = re.search(r'```\s*([\s\S]*?)```', text)
    if match:
        return match.group(1).strip()
    # Return as-is if no code blocks
    return text.strip()

HTML_SYSTEM = """You are an expert UI developer. Generate complete, beautiful, production-ready HTML/CSS/JS code.

Rules:
- Return ONLY the complete HTML file inside ```html ... ``` code block
- Use modern CSS (flexbox, grid, custom properties)
- Dark theme by default unless specified otherwise
- Include all styles inline in <style> tag
- Include all JS inline in <script> tag
- No external dependencies except Google Fonts
- Make it visually stunning with smooth animations
- Fully responsive and mobile-friendly
- Real placeholder content, not lorem ipsum
- Complete working UI, not a skeleton"""

REACT_SYSTEM = """You are an expert React developer. Generate complete, production-ready React component code.

Rules:
- Return ONLY the complete React component inside ```jsx ... ``` code block
- Use functional components with hooks (useState, useEffect, etc.)
- Use Tailwind CSS classes for styling
- Include all logic in the single component file
- Export as default
- Real placeholder content
- Beautiful, modern design
- No external imports except React hooks"""

@app.route('/')
def index():
    return send_from_directory('.', 'index.html')

@app.route('/generate', methods=['POST'])
def generate():
    body = request.json
    prompt = body.get('prompt', '').strip()
    output_type = body.get('type', 'html')  # 'html' or 'react'
    image_b64 = body.get('image', None)  # base64 image if sketch uploaded
    refine = body.get('refine', False)
    previous_code = body.get('previous_code', '')

    if not prompt and not image_b64:
        return jsonify({'error': 'Provide a prompt or image'}), 400

    # Build messages
    system = HTML_SYSTEM if output_type == 'html' else REACT_SYSTEM

    if refine and previous_code:
        user_content = f"""Here is the existing code:

```
{previous_code[:3000]}
```

Refine it based on this request: {prompt}

Return the complete updated code."""
    elif image_b64:
        # Vision not available in Groq llama, describe what to build
        user_content = f"""Build a UI based on this description: {prompt if prompt else 'the uploaded wireframe/sketch'}

Make it modern, polished and production-ready.
Output type: {output_type.upper()}"""
    else:
        user_content = f"""Build this UI: {prompt}

Output type: {output_type.upper()}
Make it complete, beautiful, and production-ready."""

    messages = [
        {'role': 'system', 'content': system},
        {'role': 'user', 'content': user_content}
    ]

    raw = call_groq(messages, max_tokens=4000)
    if not raw:
        return jsonify({'error': 'AI generation failed. Try again.'}), 500

    lang = 'html' if output_type == 'html' else 'jsx'
    code = extract_code(raw, lang)

    return jsonify({
        'code': code,
        'type': output_type,
        'prompt': prompt
    })

@app.route('/refine', methods=['POST'])
def refine():
    body = request.json
    body['refine'] = True
    return generate()

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8092, debug=False)
