from flask import Flask, request, jsonify, send_from_directory, Response
import requests, json, random, time, threading, uuid
from datetime import datetime

app = Flask(__name__)

GROQ_KEYS = [
    'os.environ.get('GROQ_API_KEY_1', '')',
    'os.environ.get('GROQ_API_KEY_2', '')',
]
GROQ_URL = 'https://api.groq.com/openai/v1/chat/completions'

# Active simulations stored in memory
simulations = {}

AGENTS = [
    {"name": "Alex Chen", "handle": "alexchen_dev", "avatar": "👨‍💻", "persona": "Senior software engineer, loves open source, skeptical of hype, pragmatic", "bias": "neutral"},
    {"name": "Crypto Karen", "handle": "karen_defi", "avatar": "🦊", "persona": "DeFi enthusiast, sees everything through crypto lens, bullish on decentralization", "bias": "positive"},
    {"name": "Dr. Sarah Mills", "handle": "drmills_policy", "avatar": "👩‍🏫", "persona": "Policy researcher, thinks about societal implications, measured and analytical", "bias": "neutral"},
    {"name": "TechBro Marcus", "handle": "marc_disrupt", "avatar": "🚀", "persona": "Silicon Valley optimist, moves fast breaks things, loves disruption", "bias": "positive"},
    {"name": "Skeptic Stan", "handle": "stan_skeptic", "avatar": "🤨", "persona": "Contrarian journalist, questions everything, always finds the dark side", "bias": "negative"},
    {"name": "Grandma Ruth", "handle": "ruth_everyday", "avatar": "👵", "persona": "Regular person, not tech-savvy, cares about practical impact on daily life", "bias": "neutral"},
    {"name": "VC Victor", "handle": "victor_capital", "avatar": "💼", "persona": "Venture capitalist, always thinking about market size and returns", "bias": "positive"},
    {"name": "Privacy Pete", "handle": "pete_privacy", "avatar": "🔐", "persona": "Digital rights activist, very concerned about surveillance and data", "bias": "negative"},
    {"name": "Econ Emma", "handle": "emma_markets", "avatar": "📈", "persona": "Economist, thinks in incentives and market forces, data-driven", "bias": "neutral"},
    {"name": "Doomer Dave", "handle": "dave_doomer", "avatar": "😱", "persona": "AI doomsayer, thinks technology is going to destroy humanity", "bias": "negative"},
    {"name": "Gen Z Zara", "handle": "zara_z", "avatar": "✨", "persona": "Gen Z social media native, cares about vibes, authenticity and climate", "bias": "neutral"},
    {"name": "Boomer Bob", "handle": "bob_traditional", "avatar": "👴", "persona": "Traditional values, resistant to change, worried about what this means for jobs", "bias": "negative"},
    {"name": "Startup Stella", "handle": "stella_founder", "avatar": "⚡", "persona": "Startup founder, sees every trend as a business opportunity", "bias": "positive"},
    {"name": "Academic Ari", "handle": "ari_research", "avatar": "🎓", "persona": "University researcher, nitpicks methodology, cites papers", "bias": "neutral"},
    {"name": "Influencer Ivy", "handle": "ivy_lifestyle", "avatar": "💅", "persona": "Lifestyle influencer, cares about how things affect personal brand and aesthetics", "bias": "positive"},
    {"name": "Union Mike", "handle": "mike_labor", "avatar": "✊", "persona": "Labor organizer, worried about workers and automation taking jobs", "bias": "negative"},
    {"name": "Conspiracy Carl", "handle": "carl_truth", "avatar": "👁️", "persona": "Sees hidden agendas everywhere, connects everything to a grand conspiracy", "bias": "negative"},
    {"name": "Optimist Olivia", "handle": "olivia_hope", "avatar": "🌟", "persona": "Eternal optimist, always finds the silver lining, believes in human progress", "bias": "positive"},
    {"name": "Trader Tom", "handle": "tom_trades", "avatar": "📊", "persona": "Day trader, everything is a buy or sell signal, thinks in price action", "bias": "neutral"},
    {"name": "Mom Melissa", "handle": "melissa_3kids", "avatar": "👩‍👧‍👦", "persona": "Parent of three, worried about children's future, practical and grounded", "bias": "neutral"},
]

SENTIMENT_SCORES = {"very_positive": 2, "positive": 1, "neutral": 0, "negative": -1, "very_negative": -2}

def call_groq(prompt, key_index=0):
    key = GROQ_KEYS[key_index % len(GROQ_KEYS)]
    try:
        resp = requests.post(GROQ_URL, headers={
            'Authorization': f'Bearer {key}',
            'Content-Type': 'application/json'
        }, json={
            'model': 'llama-3.1-8b-instant',
            'messages': [{'role': 'user', 'content': prompt}],
            'max_tokens': 300,
            'temperature': 0.9
        }, timeout=20)
        return resp.json()['choices'][0]['message']['content'].strip()
    except Exception as e:
        return None

def agent_react(agent, content, sim_id, index):
    prompt = f"""You are {agent['name']} (@{agent['handle']}) on social media.
Personality: {agent['persona']}

React to this content with a single social media post (tweet-style, max 240 chars).
Be authentic to your personality. Can be supportive, critical, concerned, excited, or sarcastic.

Content to react to:
{content[:1500]}

Return ONLY a JSON object:
{{
  "reaction": "your tweet-style reaction here",
  "sentiment": "very_positive" or "positive" or "neutral" or "negative" or "very_negative",
  "emotion": "one word emotion like: excited, worried, skeptical, hopeful, angry, confused, amused"
}}

Return ONLY the JSON, nothing else."""

    raw = call_groq(prompt, index)
    if not raw:
        return None

    try:
        # Clean JSON
        import re
        raw = re.sub(r'^```json\s*', '', raw)
        raw = re.sub(r'\s*```$', '', raw)
        data = json.loads(raw)
        return {
            'agent': agent,
            'reaction': data.get('reaction', '')[:280],
            'sentiment': data.get('sentiment', 'neutral'),
            'emotion': data.get('emotion', 'neutral'),
            'timestamp': datetime.now().strftime('%H:%M'),
            'likes': random.randint(0, 847),
            'reposts': random.randint(0, 124),
        }
    except:
        return None

def run_simulation(sim_id, content, num_agents=20):
    sim = simulations[sim_id]
    agents_to_use = random.sample(AGENTS, min(num_agents, len(AGENTS)))

    for i, agent in enumerate(agents_to_use):
        if sim['cancelled']:
            break

        result = agent_react(agent, content, sim_id, i)
        if result:
            sim['reactions'].append(result)
            sim['progress'] = int((i + 1) / len(agents_to_use) * 100)

        # Slight delay to avoid rate limits
        time.sleep(0.3)

    # Compute analytics
    sentiments = [r['sentiment'] for r in sim['reactions']]
    scores = [SENTIMENT_SCORES.get(s, 0) for s in sentiments]
    avg = sum(scores) / len(scores) if scores else 0

    counts = {}
    for s in sentiments:
        counts[s] = counts.get(s, 0) + 1

    emotions = {}
    for r in sim['reactions']:
        e = r['emotion']
        emotions[e] = emotions.get(e, 0) + 1

    sim['analytics'] = {
        'average_score': round(avg, 2),
        'overall': 'Positive' if avg > 0.3 else 'Negative' if avg < -0.3 else 'Mixed',
        'sentiment_counts': counts,
        'top_emotions': sorted(emotions.items(), key=lambda x: -x[1])[:5],
        'total_reactions': len(sim['reactions']),
        'positive_pct': round(sum(1 for s in scores if s > 0) / len(scores) * 100) if scores else 0,
        'negative_pct': round(sum(1 for s in scores if s < 0) / len(scores) * 100) if scores else 0,
    }

    sim['status'] = 'done'

@app.route('/')
def index():
    return send_from_directory('.', 'index.html')

@app.route('/simulate', methods=['POST'])
def simulate():
    body = request.json
    content = body.get('content', '').strip()
    if not content:
        return jsonify({'error': 'No content provided'}), 400

    sim_id = str(uuid.uuid4())[:8]
    simulations[sim_id] = {
        'status': 'running',
        'reactions': [],
        'analytics': {},
        'progress': 0,
        'cancelled': False,
        'content_preview': content[:100]
    }

    thread = threading.Thread(target=run_simulation, args=(sim_id, content))
    thread.daemon = True
    thread.start()

    return jsonify({'sim_id': sim_id})

@app.route('/status/<sim_id>')
def status(sim_id):
    sim = simulations.get(sim_id)
    if not sim:
        return jsonify({'error': 'Not found'}), 404
    return jsonify({
        'status': sim['status'],
        'progress': sim['progress'],
        'reaction_count': len(sim['reactions']),
        'reactions': sim['reactions'],
        'analytics': sim['analytics']
    })

@app.route('/cancel/<sim_id>', methods=['POST'])
def cancel(sim_id):
    if sim_id in simulations:
        simulations[sim_id]['cancelled'] = True
    return jsonify({'ok': True})

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8091, debug=False)
