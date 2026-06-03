# Kavutii Projects

A collection of AI-powered web tools built and deployed on a live server.

## 1. ZipBomb Detector
Upload any archive and detect if it is a zip bomb. Analyzes compression ratios and nested archives without fully extracting.
- Supports .zip .tar.gz .tgz
- Threat scoring 0-100
- Detects nested archives up to 3 levels deep

## 2. Obsidian Brain
AI-powered knowledge base. Paste a URL or text, AI categorizes it and saves clean Markdown files ready for Obsidian.
- Auto-categorizes into 9 categories
- Saves structured .md files with frontmatter
- Syncs with Obsidian via SFTP

## 3. Mirofish Agent Swarm
Drop any content and watch 20 AI agents with unique personalities react in real time.
- 20 agents: journalists, VCs, skeptics, Gen Z, economists and more
- Live Twitter-style feed
- Sentiment analytics and emotion cloud

## 4. NEXUS UI Builder
Describe a UI in plain text or upload a wireframe, AI generates complete HTML or React code instantly.
- HTML and React output
- Live preview in browser
- Refine with follow-up prompts

## 5. CRUSH Compressor
Web-based file compression and extraction tool.
- Compress: ZIP, TAR.GZ, 7Z
- Extract: upload any archive, download all files
- Files auto-deleted after 30 minutes

## Stack
- Backend: Python Flask
- AI: Groq API (Llama 3)
- Process manager: PM2
- Server: Ubuntu 22.04

Built by @kavutii
