from flask import Flask, request, jsonify, send_from_directory
import zipfile
import tarfile
import os
import tempfile
import math

app = Flask(__name__)

MAX_UPLOAD_MB = 50
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024

# Thresholds
COMPRESSION_RATIO_DANGER = 100      # 100x = definitely suspicious
COMPRESSION_RATIO_WARNING = 20      # 20x = worth flagging
MAX_SAFE_UNCOMPRESSED_GB = 1        # 1GB uncompressed = danger
NESTED_DEPTH_LIMIT = 3              # how deep to inspect nested zips
MAX_FILE_COUNT = 10000              # too many files = suspicious


def human_size(b):
    if b < 1024:
        return f"{b} B"
    elif b < 1024**2:
        return f"{b/1024:.1f} KB"
    elif b < 1024**3:
        return f"{b/1024**2:.1f} MB"
    elif b < 1024**4:
        return f"{b/1024**3:.2f} GB"
    else:
        return f"{b/1024**4:.2f} TB"


def analyze_zip(file_path, depth=0, parent_name=""):
    """Recursively analyze a zip file without fully extracting it."""
    results = {
        "files": [],
        "total_compressed": 0,
        "total_uncompressed": 0,
        "file_count": 0,
        "nested_zips": [],
        "max_depth_reached": depth,
        "warnings": [],
        "errors": []
    }

    try:
        with zipfile.ZipFile(file_path, 'r') as zf:
            infos = zf.infolist()
            results["file_count"] = len(infos)

            if len(infos) > MAX_FILE_COUNT:
                results["warnings"].append(
                    f"Excessive file count: {len(infos):,} files (limit: {MAX_FILE_COUNT:,})"
                )

            for info in infos:
                compressed = info.compress_size
                uncompressed = info.file_size
                results["total_compressed"] += compressed
                results["total_uncompressed"] += uncompressed

                ratio = (uncompressed / compressed) if compressed > 0 else 1
                file_entry = {
                    "name": info.filename,
                    "compressed": human_size(compressed),
                    "uncompressed": human_size(uncompressed),
                    "ratio": round(ratio, 1),
                    "is_nested_zip": info.filename.lower().endswith(('.zip', '.tar', '.gz', '.tar.gz', '.7z', '.rar'))
                }
                results["files"].append(file_entry)

                # Check individual file ratio
                if ratio > COMPRESSION_RATIO_DANGER:
                    results["warnings"].append(
                        f"EXTREME ratio in '{info.filename}': {ratio:.0f}x compression"
                    )
                elif ratio > COMPRESSION_RATIO_WARNING:
                    results["warnings"].append(
                        f"High ratio in '{info.filename}': {ratio:.0f}x compression"
                    )

                # Recurse into nested zips (safely, with depth limit)
                if info.filename.lower().endswith('.zip') and depth < NESTED_DEPTH_LIMIT:
                    try:
                        with tempfile.NamedTemporaryFile(suffix='.zip', delete=False) as tmp:
                            tmp.write(zf.read(info.filename))
                            tmp_path = tmp.name
                        nested = analyze_zip(tmp_path, depth + 1, info.filename)
                        nested["name"] = info.filename
                        results["nested_zips"].append(nested)
                        results["max_depth_reached"] = max(
                            results["max_depth_reached"],
                            nested["max_depth_reached"]
                        )
                        os.unlink(tmp_path)
                    except Exception as e:
                        results["errors"].append(f"Could not inspect nested zip '{info.filename}': {str(e)}")

    except zipfile.BadZipFile:
        results["errors"].append("File is not a valid ZIP archive or is corrupted.")
    except Exception as e:
        results["errors"].append(f"Analysis error: {str(e)}")

    return results


def analyze_tar(file_path):
    """Analyze tar/tar.gz files."""
    results = {
        "files": [],
        "total_compressed": os.path.getsize(file_path),
        "total_uncompressed": 0,
        "file_count": 0,
        "nested_zips": [],
        "warnings": [],
        "errors": []
    }

    try:
        with tarfile.open(file_path, 'r:*') as tf:
            members = tf.getmembers()
            results["file_count"] = len(members)

            if len(members) > MAX_FILE_COUNT:
                results["warnings"].append(
                    f"Excessive file count: {len(members):,} files"
                )

            for member in members:
                results["total_uncompressed"] += member.size
                results["files"].append({
                    "name": member.name,
                    "compressed": "N/A",
                    "uncompressed": human_size(member.size),
                    "ratio": "N/A",
                    "is_nested_zip": member.name.lower().endswith(('.zip', '.tar', '.gz'))
                })

    except Exception as e:
        results["errors"].append(f"TAR analysis error: {str(e)}")

    return results


def verdict(compressed_size, uncompressed_size, warnings, file_count, nested_count):
    """Generate a threat verdict."""
    ratio = uncompressed_size / compressed_size if compressed_size > 0 else 1
    score = 0
    reasons = []

    if ratio > COMPRESSION_RATIO_DANGER:
        score += 50
        reasons.append(f"Extreme compression ratio ({ratio:.0f}x)")
    elif ratio > COMPRESSION_RATIO_WARNING:
        score += 25
        reasons.append(f"High compression ratio ({ratio:.0f}x)")

    if uncompressed_size > MAX_SAFE_UNCOMPRESSED_GB * 1024**3:
        score += 30
        reasons.append(f"Uncompressed size exceeds {MAX_SAFE_UNCOMPRESSED_GB}GB ({human_size(uncompressed_size)})")

    if file_count > MAX_FILE_COUNT:
        score += 20
        reasons.append(f"Excessive file count ({file_count:,})")

    if nested_count > 0:
        score += 10 * nested_count
        reasons.append(f"Contains {nested_count} nested archive(s)")

    warn_count = len([w for w in warnings if 'EXTREME' in w or 'High ratio' in w])
    score += warn_count * 5

    if score >= 50:
        level = "DANGER"
        color = "#ff2d2d"
        message = "ZIP BOMB DETECTED — Do NOT extract this file."
    elif score >= 25:
        level = "WARNING"
        color = "#ffaa00"
        message = "Suspicious archive — proceed with extreme caution."
    elif score >= 10:
        level = "CAUTION"
        color = "#ffd700"
        message = "Mildly suspicious — review before extracting."
    else:
        level = "SAFE"
        color = "#00ff88"
        message = "No zip bomb characteristics detected."

    return {
        "level": level,
        "color": color,
        "message": message,
        "score": score,
        "reasons": reasons
    }


@app.route('/')
def index():
    return send_from_directory('.', 'index.html')


@app.route('/scan', methods=['POST'])
def scan():
    if 'file' not in request.files:
        return jsonify({"error": "No file uploaded"}), 400

    f = request.files['file']
    if not f.filename:
        return jsonify({"error": "Empty filename"}), 400

    # Size check
    f.seek(0, 2)
    size = f.tell()
    f.seek(0)

    if size > MAX_UPLOAD_BYTES:
        return jsonify({"error": f"File too large. Max upload size is {MAX_UPLOAD_MB}MB."}), 413

    filename = f.filename.lower()
    suffix = '.zip'
    if filename.endswith('.tar.gz') or filename.endswith('.tgz'):
        suffix = '.tar.gz'
    elif filename.endswith('.tar'):
        suffix = '.tar'

    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        f.save(tmp.name)
        tmp_path = tmp.name

    try:
        if suffix == '.zip':
            results = analyze_zip(tmp_path)
        else:
            results = analyze_tar(tmp_path)

        nested_count = len(results.get("nested_zips", []))
        v = verdict(
            results["total_compressed"],
            results["total_uncompressed"],
            results.get("warnings", []),
            results["file_count"],
            nested_count
        )

        overall_ratio = (
            results["total_uncompressed"] / results["total_compressed"]
            if results["total_compressed"] > 0 else 1
        )

        return jsonify({
            "filename": f.filename,
            "compressed_size": human_size(results["total_compressed"]),
            "uncompressed_size": human_size(results["total_uncompressed"]),
            "compression_ratio": round(overall_ratio, 1),
            "file_count": results["file_count"],
            "nested_archives": nested_count,
            "max_nesting_depth": results.get("max_depth_reached", 0),
            "top_files": results["files"][:20],
            "nested_zips": results.get("nested_zips", []),
            "warnings": results.get("warnings", []),
            "errors": results.get("errors", []),
            "verdict": v
        })

    finally:
        try:
            os.unlink(tmp_path)
        except:
            pass


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8086, debug=False)
