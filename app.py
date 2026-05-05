"""
Plagiarism Detector — Flask Web Application
=============================================
Provides a web interface for uploading documents, running plagiarism scans,
and viewing results with side-by-side highlighted comparisons.
"""

import os
import json
import uuid
import time
import tempfile
import shutil
import pymysql
import pymysql.cursors
import glob
from flask import Flask, render_template, request, jsonify, session, redirect, url_for

from parser import parse_document, preprocess
from detector import PlagiarismDetector

app = Flask(__name__)
app.secret_key = os.urandom(24)

# Store scan details in memory for fast highlighting retrieval
# while storing overview data in MySQL
scan_results_store = {}

# MySQL Configuration
# Please update the user/password if different on your system.
DB_CONFIG = {
    'host': 'localhost',
    'user': 'root',
    'password': '',
    'cursorclass': pymysql.cursors.DictCursor
}

def init_db():
    """Initialize the MySQL database and tables."""
    try:
        conn = pymysql.connect(**DB_CONFIG)
        cursor = conn.cursor()
        cursor.execute("CREATE DATABASE IF NOT EXISTS docguard")
        cursor.execute("USE docguard")
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS scans (
                id VARCHAR(8) PRIMARY KEY,
                total_documents INT,
                total_pairs_checked INT,
                flagged_pairs INT,
                scan_time REAL,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS scan_results (
                id INT AUTO_INCREMENT PRIMARY KEY,
                scan_id VARCHAR(8),
                doc1 VARCHAR(255),
                doc2 VARCHAR(255),
                overall_similarity REAL,
                jaccard_similarity REAL,
                cosine_similarity REAL,
                FOREIGN KEY(scan_id) REFERENCES scans(id) ON DELETE CASCADE
            )
        ''')
        conn.commit()
        conn.close()
        print("MySQL database initialized successfully.")
    except Exception as e:
        print(f"Warning: MySQL initialization failed (check credentials): {e}")

# Initialize DB on startup
init_db()

def get_db_connection():
    conn = pymysql.connect(**DB_CONFIG, database='docguard')
    return conn

@app.route('/')
def index():
    """Render the main dashboard / upload page."""
    total_docs = 0
    total_scans = 0
    total_issues = 0
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(id) as total_scans, SUM(total_documents) as total_docs, SUM(flagged_pairs) as total_issues FROM scans")
        row = cursor.fetchone()
        if row:
            total_docs = row.get('total_docs') or 0
            total_scans = row.get('total_scans') or 0
            total_issues = row.get('total_issues') or 0
        conn.close()
    except Exception as e:
        print(f"Error fetching dashboard stats: {e}")

    # Fallback to local files if MySQL is failing
    if total_scans == 0 and os.path.exists('scan_data'):
        files = glob.glob('scan_data/*.json')
        total_scans = len(files)
        for filepath in files:
            try:
                with open(filepath, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    res = data.get('results', {})
                    total_docs += res.get('total_documents', 0)
                    total_issues += res.get('flagged_pairs', 0)
            except Exception:
                pass

    return render_template('index.html', total_docs=total_docs, total_scans=total_scans, total_issues=total_issues)

@app.route('/my-scans')
def my_scans():
    """Render the history of scans from MySQL, with fallback to local JSON data."""
    scans = []
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM scans ORDER BY timestamp DESC")
        scans = cursor.fetchall()
        conn.close()
    except Exception as e:
        print(f"Error fetching scans from MySQL: {e}")
        
    # Fallback to local files if MySQL is failing (e.g. password issues)
    if not scans and os.path.exists('scan_data'):
        for filepath in glob.glob('scan_data/*.json'):
            try:
                with open(filepath, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    res = data.get('results', {})
                    scans.append({
                        'id': os.path.basename(filepath).replace('.json', ''),
                        'timestamp': data.get('timestamp', ''),
                        'total_documents': res.get('total_documents', 0),
                        'flagged_pairs': res.get('flagged_pairs', 0)
                    })
            except Exception:
                pass
        # Sort history newest first
        scans.sort(key=lambda x: x['timestamp'], reverse=True)

    return render_template('my_scans.html', scans=scans)

@app.route('/analytics')
def analytics():
    """Render the analytics page."""
    total_docs = 0
    total_flags = 0
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT SUM(total_documents) as total_docs, SUM(flagged_pairs) as total_flags FROM scans")
        row = cursor.fetchone()
        if row:
            total_docs = row.get('total_docs') or 0
            total_flags = row.get('total_flags') or 0
        conn.close()
    except Exception as e:
        print(f"Error fetching analytics: {e}")
        
    # Fallback if DB fails
    if total_docs == 0 and os.path.exists('scan_data'):
        for filepath in glob.glob('scan_data/*.json'):
            try:
                with open(filepath, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    res = data.get('results', {})
                    total_docs += res.get('total_documents', 0)
                    total_flags += res.get('flagged_pairs', 0)
            except Exception:
                pass
                
    return render_template('analytics.html', total_docs=total_docs, total_flags=total_flags)

@app.route('/settings')
def settings():
    return render_template('settings.html')

@app.route('/notifications')
def notifications():
    return render_template('notifications.html')

@app.route('/scan', methods=['POST'])
def scan():
    try:
        threshold = float(request.form.get('threshold', 0.3))
        k = int(request.form.get('k', 5))
        files = request.files.getlist('files')

        if len(files) < 2:
            return jsonify({'error': 'Please upload at least 2 files.'}), 400

        temp_dir = tempfile.mkdtemp()
        try:
            texts = {}
            originals = {}
            file_info = {}

            for file in files:
                if file.filename:
                    filename = file.filename
                    ext = os.path.splitext(filename)[1].lower()
                    if ext not in {'.txt', '.docx', '.pdf'}:
                        continue

                    filepath = os.path.join(temp_dir, filename)
                    file.save(filepath)

                    try:
                        original = parse_document(filepath)
                        originals[filename] = original
                        texts[filename] = preprocess(original)
                    except Exception as e:
                        pass

            if len(texts) < 2:
                return jsonify({'error': 'Need at least 2 valid documents.'}), 400

            detector = PlagiarismDetector(k=k, threshold=threshold)
            results = detector.scan_folder(file_texts=texts, file_originals=originals)

            scan_id = str(uuid.uuid4())[:8]
            
            # Save overview data to MySQL
            try:
                conn = get_db_connection()
                cursor = conn.cursor()
                cursor.execute(
                    "INSERT INTO scans (id, total_documents, total_pairs_checked, flagged_pairs, scan_time) VALUES (%s, %s, %s, %s, %s)",
                    (scan_id, results['total_documents'], results['total_pairs_checked'], results['flagged_pairs'], results['scan_time'])
                )
                
                for r in results['all_results']:
                    cursor.execute(
                        "INSERT INTO scan_results (scan_id, doc1, doc2, overall_similarity, jaccard_similarity, cosine_similarity) VALUES (%s, %s, %s, %s, %s, %s)",
                        (scan_id, r['doc1'], r['doc2'], r['overall_similarity'], r['jaccard_similarity'], r['cosine_similarity'])
                    )
                conn.commit()
                conn.close()
            except Exception as e:
                print(f"Error saving to MySQL: {e}")

            scan_record = {
                'results': results,
                'timestamp': time.strftime('%Y-%m-%d %H:%M:%S')
            }

            # Keep full details in memory for fast access
            scan_results_store[scan_id] = scan_record

            # Persist full details to disk for history
            os.makedirs('scan_data', exist_ok=True)
            try:
                with open(os.path.join('scan_data', f'{scan_id}.json'), 'w', encoding='utf-8') as f:
                    json.dump(scan_record, f)
            except Exception as e:
                print(f"Error saving scan JSON to disk: {e}")

            shutil.rmtree(temp_dir, ignore_errors=True)

            return jsonify({
                'success': True,
                'scan_id': scan_id,
                'summary': {
                    'total_documents': results['total_documents'],
                    'total_pairs_checked': results['total_pairs_checked'],
                    'flagged_pairs': results['flagged_pairs'],
                    'scan_time': results['scan_time']
                },
                'results': _serialize_results(results['results']),
                'all_results': _serialize_results(results['all_results'])
            })

        except Exception as e:
            shutil.rmtree(temp_dir, ignore_errors=True)
            raise e
    except Exception as e:
        return jsonify({'error': str(e)}), 500


def get_scan_data(scan_id):
    if scan_id in scan_results_store:
        return scan_results_store[scan_id]
    
    filepath = os.path.join('scan_data', f'{scan_id}.json')
    if os.path.exists(filepath):
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                scan_data = json.load(f)
                scan_results_store[scan_id] = scan_data
                return scan_data
        except Exception as e:
            print(f"Error loading scan data from disk: {e}")
    return None

@app.route('/compare')
def compare():
    scan_id = request.args.get('scan_id', '')
    doc1_name = request.args.get('doc1', '')
    doc2_name = request.args.get('doc2', '')

    scan_data = get_scan_data(scan_id)
    if not scan_data:
        return render_template('results.html', error='Detailed comparison data is no longer available. Please run a new scan.')

    results = scan_data['results']

    comparison = None
    for result in results['all_results']:
        if (result['doc1'] == doc1_name and result['doc2'] == doc2_name) or \
           (result['doc1'] == doc2_name and result['doc2'] == doc1_name):
            comparison = result
            break

    if not comparison:
        return render_template('results.html', error='Comparison not found.')

    return render_template('results.html',
                           scan_id=scan_id,
                           comparison=comparison,
                           mode='compare')

@app.route('/results')
def results():
    scan_id = request.args.get('scan_id', '')

    scan_data = get_scan_data(scan_id)
    if not scan_data:
        return render_template('results.html', error='Detailed results are no longer available. Please run a new scan.')

    return render_template('results.html',
                           scan_id=scan_id,
                           scan_data=scan_data,
                           mode='overview')

def _serialize_results(results_list):
    serialized = []
    for r in results_list:
        sr = {
            'doc1': r['doc1'],
            'doc2': r['doc2'],
            'jaccard_similarity': r['jaccard_similarity'],
            'cosine_similarity': r['cosine_similarity'],
            'match_coverage': r['match_coverage'],
            'overall_similarity': r['overall_similarity'],
            'exact_matches': [
                {
                    'text': m['text'][:200],
                    'length': m['length'],
                    'word_pos1': m['word_pos1'],
                    'word_pos2': m['word_pos2']
                }
                for m in r['exact_matches']
            ],
            'highlights': r.get('highlights', {})
        }
        serialized.append(sr)
    return serialized

if __name__ == '__main__':
    app.run(debug=True, port=5000)
