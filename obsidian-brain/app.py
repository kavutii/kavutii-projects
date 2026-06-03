from flask import Flask, request, jsonify, send_from_directory
import os, re, json, datetime, requests
from bs4 import BeautifulSoup

app = Flask(__name__)

VAULT_ROOT = '/root/vault'
GROQ_API_KEY = 'os.environ.get('GROQ_API_KEY_2', '')'
GROQ_URL = 'https://api.groq.com/openai/v1/chat/completions'

CATEGORIES = ['AI', 'Tech', 'Business', 'Security', 'Productivity', 'Finance', 'Science', 'Health', 'Other']

def ensure_vault():
    for cat in CATEGORIES:
        os.makedirs(os.path.join(VAULT_ROOT, cat), exist_ok=True)

def fetch_url(url):
    try:
        headers = {'User-Agent': 'Mozilla/5.0 (compatible; ObsidianBot/1.0)'}
        resp = requests.get(url, headers=headers, timeout=15)
        soup = BeautifulSoup(resp.text, 'html.parser')
        # Remove scripts, styles, nav
        for tag in soup(['script', 'style', 'nav', 'footer', 'header', 'aside']):
            tag.decompose()
        # Get main content
        article = soup.find('article') or soup.find('main') or soup.find('body')
        text = article.get_text(separator='\n', strip=True) if article else soup.get_text()
        # Clean up whitespace
        lines = [l.strip() for l in text.split('\n') if l.strip()]
        text = '\n'.join(lines)
        title = soup.title.string.strip() if soup.title else url
        return title, text[:8000]  # cap at 8000 chars for Groq
    except Exception as e:
        return url, f"Could not fetch URL: {str(e)}"

def ai_organize(title, content, source_url=''):
    prompt = f"""You are an Obsidian note organizer. Given this content, return ONLY a JSON object with these fields:
- title: clean, concise note title (string)
- category: exactly one of {CATEGORIES}
- tags: list of 3-6 relevant lowercase tags (array of strings)
- summary: 2-4 sentence summary of the key points (string)
- key_points: list of 3-6 bullet points of the most important information (array of strings)

Content title: {title}
Content:
{content[:4000]}

Return ONLY the JSON object, no other text."""

    try:
        resp = requests.post(GROQ_URL, headers={
            'Authorization': f'Bearer {GROQ_API_KEY}',
            'Content-Type': 'application/json'
        }, json={
            'model': 'llama-3.1-8b-instant',
            'messages': [{'role': 'user', 'content': prompt}],
            'max_tokens': 800,
            'temperature': 0.3
        }, timeout=30)

        text = resp.json()['choices'][0]['message']['content'].strip()
        # Strip markdown code fences if present
        text = re.sub(r'^```json\s*', '', text)
        text = re.sub(r'\s*```$', '', text)
        return json.loads(text)
    except Exception as e:
        # Fallback if AI fails
        return {
            'title': title[:80],
            'category': 'Other',
            'tags': ['untagged'],
            'summary': content[:300],
            'key_points': ['See full content below']
        }

def save_note(data, raw_content, source_url=''):
    ensure_vault()
    category = data.get('category', 'Other')
    if category not in CATEGORIES:
        category = 'Other'

    # Sanitize filename
    title = data.get('title', 'Untitled')
    filename = re.sub(r'[^\w\s-]', '', title).strip()
    filename = re.sub(r'\s+', '_', filename)[:60]
    timestamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    filename = f"{filename}_{timestamp}.md"

    # Build markdown
    tags_str = ' '.join([f'#{t}' for t in data.get('tags', [])])
    key_points = '\n'.join([f'- {p}' for p in data.get('key_points', [])])
    date_str = datetime.datetime.now().strftime('%Y-%m-%d %H:%M')

    md = f"""---
title: "{title}"
date: {date_str}
category: {category}
tags: [{', '.join(data.get('tags', []))}]
source: "{source_url}"
---

# {title}

## Summary
{data.get('summary', '')}

## Key Points
{key_points}

## Tags
{tags_str}

---
*Saved via Obsidian Brain on {date_str}*
"""

    filepath = os.path.join(VAULT_ROOT, category, filename)
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(md)

    return filepath, category, filename

def list_notes():
    ensure_vault()
    notes = []
    for cat in CATEGORIES:
        cat_path = os.path.join(VAULT_ROOT, cat)
        if os.path.exists(cat_path):
            for fname in sorted(os.listdir(cat_path), reverse=True):
                if fname.endswith('.md'):
                    fpath = os.path.join(cat_path, fname)
                    stat = os.stat(fpath)
                    # Read title from frontmatter
                    with open(fpath, 'r') as f:
                        first_lines = f.read(500)
                    title_match = re.search(r'^title:\s*"?(.+?)"?\s*$', first_lines, re.MULTILINE)
                    title = title_match.group(1) if title_match else fname.replace('.md', '')
                    notes.append({
                        'title': title,
                        'category': cat,
                        'filename': fname,
                        'size': stat.st_size,
                        'modified': datetime.datetime.fromtimestamp(stat.st_mtime).strftime('%Y-%m-%d %H:%M')
                    })
    return notes

@app.route('/')
def index():
    return send_from_directory('.', 'index.html')

@app.route('/clip', methods=['POST'])
def clip():
    body = request.json
    url = body.get('url', '').strip()
    text = body.get('text', '').strip()

    if not url and not text:
        return jsonify({'error': 'Provide a URL or text'}), 400

    # Fetch URL if provided
    if url:
        title, content = fetch_url(url)
        if text:
            content = text + '\n\n' + content
    else:
        title = text[:60] + '...' if len(text) > 60 else text
        content = text

    # AI organize
    data = ai_organize(title, content, url)

    # Save note
    filepath, category, filename = save_note(data, content, url)

    return jsonify({
        'success': True,
        'title': data.get('title'),
        'category': category,
        'tags': data.get('tags', []),
        'summary': data.get('summary'),
        'key_points': data.get('key_points', []),
        'filename': filename,
        'filepath': filepath
    })

@app.route('/notes')
def notes():
    return jsonify(list_notes())

@app.route('/note/<category>/<filename>')
def get_note(category, filename):
    if '..' in category or '..' in filename:
        return jsonify({'error': 'Invalid path'}), 400
    filepath = os.path.join(VAULT_ROOT, category, filename)
    if not os.path.exists(filepath):
        return jsonify({'error': 'Not found'}), 404
    with open(filepath, 'r') as f:
        content = f.read()
    return jsonify({'content': content})

@app.route('/stats')
def stats():
    ensure_vault()
    total = 0
    by_cat = {}
    for cat in CATEGORIES:
        cat_path = os.path.join(VAULT_ROOT, cat)
        count = len([f for f in os.listdir(cat_path) if f.endswith('.md')]) if os.path.exists(cat_path) else 0
        by_cat[cat] = count
        total += count
    return jsonify({'total': total, 'by_category': by_cat})

if __name__ == '__main__':
    ensure_vault()
    app.run(host='0.0.0.0', port=8087, debug=False)
