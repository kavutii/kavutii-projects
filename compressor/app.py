from flask import Flask, request, jsonify, send_from_directory, send_file
import os, zipfile, tarfile, tempfile, shutil, uuid, time, threading

app = Flask(__name__)

UPLOAD_DIR = '/tmp/compressor'
MAX_FILE_SIZE = 100 * 1024 * 1024  # 100MB per file
MAX_TOTAL_SIZE = 200 * 1024 * 1024  # 200MB total

os.makedirs(UPLOAD_DIR, exist_ok=True)

def human_size(b):
    for unit in ['B','KB','MB','GB']:
        if b < 1024: return f"{b:.1f} {unit}"
        b /= 1024
    return f"{b:.1f} TB"

def cleanup_old_files():
    """Delete temp files older than 30 minutes"""
    while True:
        time.sleep(300)
        now = time.time()
        for f in os.listdir(UPLOAD_DIR):
            fp = os.path.join(UPLOAD_DIR, f)
            try:
                if os.path.isdir(fp) and now - os.path.getmtime(fp) > 1800:
                    shutil.rmtree(fp)
                elif os.path.isfile(fp) and now - os.path.getmtime(fp) > 1800:
                    os.unlink(fp)
            except: pass

# Start cleanup thread
t = threading.Thread(target=cleanup_old_files, daemon=True)
t.start()

@app.route('/')
def index():
    return send_from_directory('.', 'index.html')

@app.route('/compress', methods=['POST'])
def compress():
    files = request.files.getlist('files')
    fmt = request.form.get('format', 'zip')
    archive_name = request.form.get('name', 'archive').strip() or 'archive'

    if not files:
        return jsonify({'error': 'No files uploaded'}), 400

    # Validate sizes
    total = 0
    for f in files:
        f.seek(0, 2)
        size = f.tell()
        f.seek(0)
        if size > MAX_FILE_SIZE:
            return jsonify({'error': f'{f.filename} exceeds 100MB limit'}), 413
        total += size
    if total > MAX_TOTAL_SIZE:
        return jsonify({'error': 'Total size exceeds 200MB limit'}), 413

    session_id = str(uuid.uuid4())[:8]
    session_dir = os.path.join(UPLOAD_DIR, session_id)
    os.makedirs(session_dir)

    # Save uploaded files
    saved = []
    original_size = 0
    for f in files:
        filename = os.path.basename(f.filename) or 'file'
        filepath = os.path.join(session_dir, filename)
        f.save(filepath)
        size = os.path.getsize(filepath)
        original_size += size
        saved.append((filepath, filename, size))

    # Compress
    try:
        if fmt == 'zip':
            out_path = os.path.join(UPLOAD_DIR, f'{archive_name}_{session_id}.zip')
            with zipfile.ZipFile(out_path, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
                for filepath, filename, _ in saved:
                    zf.write(filepath, filename)

        elif fmt == 'tar.gz':
            out_path = os.path.join(UPLOAD_DIR, f'{archive_name}_{session_id}.tar.gz')
            with tarfile.open(out_path, 'w:gz', compresslevel=9) as tf:
                for filepath, filename, _ in saved:
                    tf.add(filepath, arcname=filename)

        elif fmt == '7z':
            try:
                import py7zr
                out_path = os.path.join(UPLOAD_DIR, f'{archive_name}_{session_id}.7z')
                with py7zr.SevenZipFile(out_path, 'w') as szf:
                    for filepath, filename, _ in saved:
                        szf.write(filepath, filename)
            except ImportError:
                # Fallback to zip if py7zr not installed
                fmt = 'zip'
                out_path = os.path.join(UPLOAD_DIR, f'{archive_name}_{session_id}.zip')
                with zipfile.ZipFile(out_path, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
                    for filepath, filename, _ in saved:
                        zf.write(filepath, filename)
                return jsonify({'error': '7z not available, install py7zr. Falling back to zip.'}), 400

        compressed_size = os.path.getsize(out_path)
        ratio = round((1 - compressed_size / original_size) * 100, 1) if original_size > 0 else 0

        # Cleanup session dir
        shutil.rmtree(session_dir, ignore_errors=True)

        return jsonify({
            'success': True,
            'download_id': f'{archive_name}_{session_id}.{fmt if fmt != "tar.gz" else "tar.gz"}',
            'filename': os.path.basename(out_path),
            'original_size': human_size(original_size),
            'compressed_size': human_size(compressed_size),
            'ratio': ratio,
            'file_count': len(saved),
            'format': fmt
        })

    except Exception as e:
        shutil.rmtree(session_dir, ignore_errors=True)
        return jsonify({'error': str(e)}), 500

@app.route('/extract', methods=['POST'])
def extract():
    f = request.files.get('file')
    if not f:
        return jsonify({'error': 'No file uploaded'}), 400

    f.seek(0, 2)
    size = f.tell()
    f.seek(0)
    if size > MAX_FILE_SIZE:
        return jsonify({'error': 'File exceeds 100MB limit'}), 413

    session_id = str(uuid.uuid4())[:8]
    session_dir = os.path.join(UPLOAD_DIR, f'extract_{session_id}')
    os.makedirs(session_dir)

    filename = f.filename.lower()
    suffix = '.zip'
    if filename.endswith('.tar.gz') or filename.endswith('.tgz'):
        suffix = '.tar.gz'
    elif filename.endswith('.tar'):
        suffix = '.tar'
    elif filename.endswith('.7z'):
        suffix = '.7z'

    tmp_path = os.path.join(session_dir, 'archive' + suffix)
    f.save(tmp_path)

    extract_dir = os.path.join(session_dir, 'extracted')
    os.makedirs(extract_dir)

    try:
        files_extracted = []

        if suffix == '.zip':
            with zipfile.ZipFile(tmp_path, 'r') as zf:
                # Safety check - no path traversal
                for member in zf.namelist():
                    if '..' in member or member.startswith('/'):
                        continue
                    zf.extract(member, extract_dir)
                    fp = os.path.join(extract_dir, member)
                    if os.path.isfile(fp):
                        files_extracted.append({
                            'name': member,
                            'size': human_size(os.path.getsize(fp))
                        })

        elif suffix in ('.tar.gz', '.tar'):
            mode = 'r:gz' if suffix == '.tar.gz' else 'r:'
            with tarfile.open(tmp_path, mode) as tf:
                for member in tf.getmembers():
                    if '..' in member.name or member.name.startswith('/'):
                        continue
                    tf.extract(member, extract_dir, set_attrs=False)
                    fp = os.path.join(extract_dir, member.name)
                    if os.path.isfile(fp):
                        files_extracted.append({
                            'name': member.name,
                            'size': human_size(member.size)
                        })

        elif suffix == '.7z':
            try:
                import py7zr
                with py7zr.SevenZipFile(tmp_path, 'r') as szf:
                    szf.extractall(extract_dir)
                    for root, dirs, fnames in os.walk(extract_dir):
                        for fname in fnames:
                            fp = os.path.join(root, fname)
                            rel = os.path.relpath(fp, extract_dir)
                            files_extracted.append({
                                'name': rel,
                                'size': human_size(os.path.getsize(fp))
                            })
            except ImportError:
                return jsonify({'error': '7z extraction requires py7zr. Run: pip3 install py7zr'}), 400

        # Re-zip everything for download
        out_path = os.path.join(UPLOAD_DIR, f'extracted_{session_id}.zip')
        with zipfile.ZipFile(out_path, 'w', zipfile.ZIP_DEFLATED) as zf:
            for root, dirs, fnames in os.walk(extract_dir):
                for fname in fnames:
                    fp = os.path.join(root, fname)
                    rel = os.path.relpath(fp, extract_dir)
                    zf.write(fp, rel)

        shutil.rmtree(session_dir, ignore_errors=True)

        return jsonify({
            'success': True,
            'filename': f'extracted_{session_id}.zip',
            'files': files_extracted[:50],
            'total_files': len(files_extracted)
        })

    except Exception as e:
        shutil.rmtree(session_dir, ignore_errors=True)
        return jsonify({'error': str(e)}), 500

@app.route('/download/<filename>')
def download(filename):
    # Security: only allow files from our temp dir
    if '..' in filename or '/' in filename:
        return 'Invalid', 400
    filepath = os.path.join(UPLOAD_DIR, filename)
    if not os.path.exists(filepath):
        return 'File not found or expired', 404
    return send_file(filepath, as_attachment=True, download_name=filename)

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8093, debug=False)
