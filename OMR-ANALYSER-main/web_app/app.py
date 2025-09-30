# File: web_app/app.py
# Enhanced web_app/app.py - Complete OMR Web Application with Analytics
# Author: Enhanced for Innomatics Research Labs OMR System
from flask import Flask, request, jsonify, render_template, send_file, redirect, url_for, Response
import os
import base64
from werkzeug.utils import secure_filename
from datetime import datetime, timedelta
import json
import csv
from io import StringIO, BytesIO
import sys
import sqlite3
import uuid
import logging
from PIL import Image
import cv2
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')  # Use non-interactive backend
import matplotlib.pyplot as plt
import seaborn as sns
from collections import defaultdict

# Add the project root to the Python path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

# Import the enhanced OMR processor
try:
    from omr_engine.omr_core import EnhancedOMRProcessor as OMRProcessor
except ImportError:
    # Fallback to original if enhanced version not available
    try:
        from enhanced_omr_core import EnhancedOMRProcessor as OMRProcessor
    except ImportError:
        from omr_engine.omr_core import OMRProcessor

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Configuration
UPLOAD_FOLDER = os.path.join(os.getcwd(), '..', 'data', 'uploads')
DATABASE_PATH = os.path.join(os.getcwd(), '..', 'data', 'results.db')
REPORTS_FOLDER = os.path.join(os.getcwd(), '..', 'data', 'reports')

for folder in [UPLOAD_FOLDER, os.path.dirname(DATABASE_PATH), REPORTS_FOLDER]:
    os.makedirs(folder, exist_ok=True)

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size

# Load config and answer key
CONFIG_PATH = os.path.join(os.path.dirname(__file__), '..', 'data', 'config.json')
KEY_PATH = os.path.join(os.path.dirname(__file__), '..', 'data', 'answer_key.json')

try:
    with open(CONFIG_PATH) as f:
        CONFIG = json.load(f)
    SETS = CONFIG.get('sets', ['A', 'B', 'C', 'D'])
    omr = OMRProcessor(KEY_PATH, CONFIG_PATH)
    logger.info("Enhanced OMR processor initialized successfully")
except Exception as e:
    logger.error(f"Failed to initialize OMR processor: {e}")
    SETS = ['A', 'B', 'C', 'D']
    omr = None

# Enhanced Database Schema
def init_database():
    """Initialize SQLite database with enhanced schema"""
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    
    # Main results table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS results (
            id TEXT PRIMARY KEY,
            student_id TEXT,
            filename TEXT NOT NULL,
            set_id TEXT NOT NULL,
            total_score INTEGER,
            total_questions INTEGER,
            accuracy_percentage REAL,
            multi_marks INTEGER DEFAULT 0,
            blank_answers INTEGER DEFAULT 0,
            subject_scores TEXT,
            quality_metrics TEXT,
            processing_time REAL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            error_message TEXT,
            image_path TEXT,
            debug_image_path TEXT
        )
    ''')
    
    # Detailed answers table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS detailed_answers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            result_id TEXT NOT NULL,
            question_number INTEGER NOT NULL,
            subject TEXT NOT NULL,
            subject_display TEXT NOT NULL,
            marked_answer TEXT,
            correct_answer TEXT,
            is_correct BOOLEAN,
            is_multi_mark BOOLEAN DEFAULT FALSE,
            is_blank BOOLEAN DEFAULT FALSE,
            confidence REAL,
            FOREIGN KEY (result_id) REFERENCES results (id)
        )
    ''')
    
    # Analytics aggregation table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS analytics_summary (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            set_id TEXT NOT NULL,
            subject TEXT NOT NULL,
            total_questions INTEGER,
            correct_answers INTEGER,
            incorrect_answers INTEGER,
            multi_marks INTEGER,
            blank_answers INTEGER,
            avg_accuracy REAL,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    conn.commit()
    conn.close()

def save_result_to_db(result_data):
    """Enhanced result saving with analytics update"""
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    
    try:
        result_id = str(uuid.uuid4())
        
        # Save main result
        cursor.execute('''
            INSERT INTO results 
            (id, student_id, filename, set_id, total_score, total_questions, accuracy_percentage, 
             multi_marks, blank_answers, subject_scores, quality_metrics, processing_time, 
             error_message, image_path, debug_image_path)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            result_id,
            result_data.get('student_id', ''),
            result_data.get('filename', ''),
            result_data.get('set_id', ''),
            result_data.get('total_score'),
            result_data.get('total_questions'),
            result_data.get('accuracy_percentage'),
            result_data.get('multi_marks', 0),
            result_data.get('blank_answers', 0),
            json.dumps(result_data.get('subject_scores', {})),
            json.dumps(result_data.get('quality_metrics', {})),
            result_data.get('processing_time', 0),
            result_data.get('error'),
            result_data.get('image_path', ''),
            result_data.get('debug_image_path', '')
        ))
        
        # Save detailed answers
        if 'answers' in result_data:
            for answer in result_data['answers']:
                cursor.execute('''
                    INSERT INTO detailed_answers
                    (result_id, question_number, subject, subject_display, marked_answer, 
                     correct_answer, is_correct, is_multi_mark, is_blank, confidence)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    result_id,
                    answer['question'],
                    answer['subject'],
                    answer['subject_display'],
                    answer['marked'],
                    answer['correct'],
                    answer['is_correct'],
                    answer.get('is_multi_mark', False),
                    answer.get('is_blank', False),
                    answer.get('confidence', 0.0)
                ))
        
        # Update analytics
        update_analytics_summary(result_data)
        
        conn.commit()
        return result_id
        
    except Exception as e:
        logger.error(f"Database error: {e}")
        conn.rollback()
        return None
    finally:
        conn.close()

def update_analytics_summary(result_data):
    """Update analytics summary for dashboard"""
    if 'error' in result_data or 'subject_scores' not in result_data:
        return
    
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    
    try:
        date_str = datetime.now().strftime('%Y-%m-%d')
        set_id = result_data['set_id']
        
        for subject, scores in result_data['subject_scores'].items():
            # Check if record exists
            cursor.execute('''
                SELECT id, total_questions, correct_answers, incorrect_answers, 
                       multi_marks, blank_answers, avg_accuracy
                FROM analytics_summary 
                WHERE date = ? AND set_id = ? AND subject = ?
            ''', (date_str, set_id, subject))
            
            existing = cursor.fetchone()
            
            if existing:
                # Update existing record
                new_total = existing[1] + scores['total']
                new_correct = existing[2] + scores['score']
                new_incorrect = existing[3] + (scores['total'] - scores['score'])
                new_avg = (new_correct / new_total) * 100 if new_total > 0 else 0
                
                cursor.execute('''
                    UPDATE analytics_summary 
                    SET total_questions = ?, correct_answers = ?, incorrect_answers = ?,
                        avg_accuracy = ?, updated_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                ''', (new_total, new_correct, new_incorrect, new_avg, existing[0]))
            else:
                # Create new record
                cursor.execute('''
                    INSERT INTO analytics_summary 
                    (date, set_id, subject, total_questions, correct_answers, 
                     incorrect_answers, multi_marks, blank_answers, avg_accuracy)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    date_str, set_id, subject, scores['total'], scores['score'],
                    scores['total'] - scores['score'], 0, 0, scores['percentage']
                ))
        
        conn.commit()
    except Exception as e:
        logger.error(f"Analytics update error: {e}")
    finally:
        conn.close()

def get_analytics_data(days=7):
    """Get analytics data for dashboard"""
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    
    # Get date range
    end_date = datetime.now()
    start_date = end_date - timedelta(days=days)
    
    # Overall statistics
    cursor.execute('''
        SELECT COUNT(*) as total_processed,
               SUM(CASE WHEN error_message IS NULL THEN 1 ELSE 0 END) as successful,
               AVG(CASE WHEN accuracy_percentage IS NOT NULL THEN accuracy_percentage ELSE 0 END) as avg_accuracy,
               SUM(multi_marks) as total_multi_marks,
               SUM(blank_answers) as total_blanks,
               AVG(processing_time) as avg_processing_time
        FROM results 
        WHERE created_at >= ?
    ''', (start_date.isoformat(),))
    
    stats = cursor.fetchone()
    
    # Subject-wise performance
    cursor.execute('''
        SELECT da.subject_display, 
               AVG(CASE WHEN da.is_correct THEN 100.0 ELSE 0.0 END) as avg_accuracy,
               COUNT(*) as total_questions,
               SUM(CASE WHEN da.is_correct THEN 1 ELSE 0 END) as correct_answers,
               SUM(CASE WHEN da.is_multi_mark THEN 1 ELSE 0 END) as multi_marks,
               SUM(CASE WHEN da.is_blank THEN 1 ELSE 0 END) as blanks
        FROM detailed_answers da
        JOIN results r ON da.result_id = r.id
        WHERE r.created_at >= ? AND r.error_message IS NULL
        GROUP BY da.subject_display
        ORDER BY avg_accuracy DESC
    ''', (start_date.isoformat(),))
    
    subject_stats = cursor.fetchall()
    
    # Daily trends
    cursor.execute('''
        SELECT DATE(created_at) as date,
               COUNT(*) as sheets_processed,
               AVG(accuracy_percentage) as avg_accuracy,
               COUNT(DISTINCT set_id) as sets_used
        FROM results 
        WHERE created_at >= ? AND error_message IS NULL
        GROUP BY DATE(created_at)
        ORDER BY date
    ''', (start_date.isoformat(),))
    
    daily_trends = cursor.fetchall()
    
    # Set-wise performance
    cursor.execute('''
        SELECT set_id,
               COUNT(*) as sheets_processed,
               AVG(accuracy_percentage) as avg_accuracy,
               MIN(accuracy_percentage) as min_accuracy,
               MAX(accuracy_percentage) as max_accuracy
        FROM results 
        WHERE created_at >= ? AND error_message IS NULL
        GROUP BY set_id
        ORDER BY avg_accuracy DESC
    ''', (start_date.isoformat(),))
    
    set_stats = cursor.fetchall()
    
    conn.close()
    
    return {
        'overall': {
            'total_processed': stats[0] or 0,
            'successful': stats[1] or 0,
            'success_rate': round((stats[1] or 0) / max(stats[0] or 1, 1) * 100, 2),
            'avg_accuracy': round(stats[2] or 0, 2),
            'total_multi_marks': stats[3] or 0,
            'total_blanks': stats[4] or 0,
            'avg_processing_time': round(stats[5] or 0, 2)
        },
        'subjects': [
            {
                'name': row[0],
                'accuracy': round(row[1], 2),
                'total_questions': row[2],
                'correct_answers': row[3],
                'multi_marks': row[4],
                'blanks': row[5]
            } for row in subject_stats
        ],
        'daily_trends': [
            {
                'date': row[0],
                'sheets_processed': row[1],
                'avg_accuracy': round(row[2] or 0, 2),
                'sets_used': row[3]
            } for row in daily_trends
        ],
        'sets': [
            {
                'set_id': row[0],
                'sheets_processed': row[1],
                'avg_accuracy': round(row[2], 2),
                'min_accuracy': round(row[3], 2),
                'max_accuracy': round(row[4], 2)
            } for row in set_stats
        ]
    }

def generate_analytics_charts():
    """Generate analytics charts for dashboard"""
    analytics = get_analytics_data(30)  # Last 30 days
    charts = {}
    
    # Set style
    plt.style.use('seaborn-v0_8-whitegrid')
    
    # Subject performance chart
    if analytics['subjects']:
        fig, ax = plt.subplots(figsize=(12, 6))
        subjects = [s['name'] for s in analytics['subjects']]
        accuracies = [s['accuracy'] for s in analytics['subjects']]
        
        bars = ax.bar(subjects, accuracies, color='steelblue', alpha=0.7)
        ax.set_title('Subject-wise Performance', fontsize=16, fontweight='bold')
        ax.set_ylabel('Accuracy (%)', fontsize=12)
        ax.set_xlabel('Subjects', fontsize=12)
        ax.set_ylim(0, 100)
        
        # Add value labels on bars
        for bar, acc in zip(bars, accuracies):
            height = bar.get_height()
            ax.text(bar.get_x() + bar.get_width()/2., height + 1,
                   f'{acc:.1f}%', ha='center', va='bottom', fontweight='bold')
        
        plt.xticks(rotation=45, ha='right')
        plt.tight_layout()
        
        chart_path = os.path.join(REPORTS_FOLDER, 'subject_performance.png')
        plt.savefig(chart_path, dpi=300, bbox_inches='tight')
        plt.close()
        charts['subject_performance'] = chart_path
    
    # Daily trends chart
    if analytics['daily_trends']:
        fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12, 10))
        
        dates = [t['date'] for t in analytics['daily_trends']]
        sheets = [t['sheets_processed'] for t in analytics['daily_trends']]
        accuracies = [t['avg_accuracy'] for t in analytics['daily_trends']]
        
        # Sheets processed
        ax1.plot(dates, sheets, marker='o', color='green', linewidth=2)
        ax1.set_title('Daily Processing Volume', fontsize=14, fontweight='bold')
        ax1.set_ylabel('Sheets Processed', fontsize=12)
        ax1.grid(True, alpha=0.3)
        
        # Average accuracy
        ax2.plot(dates, accuracies, marker='s', color='orange', linewidth=2)
        ax2.set_title('Daily Average Accuracy', fontsize=14, fontweight='bold')
        ax2.set_ylabel('Accuracy (%)', fontsize=12)
        ax2.set_xlabel('Date', fontsize=12)
        ax2.grid(True, alpha=0.3)
        
        plt.xticks(rotation=45, ha='right')
        plt.tight_layout()
        
        chart_path = os.path.join(REPORTS_FOLDER, 'daily_trends.png')
        plt.savefig(chart_path, dpi=300, bbox_inches='tight')
        plt.close()
        charts['daily_trends'] = chart_path
    
    # Set comparison chart
    if analytics['sets']:
        fig, ax = plt.subplots(figsize=(10, 6))
        sets = [s['set_id'] for s in analytics['sets']]
        avg_acc = [s['avg_accuracy'] for s in analytics['sets']]
        min_acc = [s['min_accuracy'] for s in analytics['sets']]
        max_acc = [s['max_accuracy'] for s in analytics['sets']]
        
        x = range(len(sets))
        ax.bar(x, avg_acc, alpha=0.7, color='skyblue', label='Average')
        ax.errorbar(x, avg_acc, 
                   yerr=[np.array(avg_acc) - np.array(min_acc), 
                         np.array(max_acc) - np.array(avg_acc)],
                   fmt='none', color='black', capsize=5)
        
        ax.set_title('Set-wise Performance Comparison', fontsize=16, fontweight='bold')
        ax.set_ylabel('Accuracy (%)', fontsize=12)
        ax.set_xlabel('Answer Sets', fontsize=12)
        ax.set_xticks(x)
        ax.set_xticklabels(sets)
        ax.legend()
        ax.set_ylim(0, 100)
        
        plt.tight_layout()
        
        chart_path = os.path.join(REPORTS_FOLDER, 'set_comparison.png')
        plt.savefig(chart_path, dpi=300, bbox_inches='tight')
        plt.close()
        charts['set_comparison'] = chart_path
    
    return charts

# Initialize database
init_database()

# Routes
@app.route('/')
def index():
    """Enhanced main page with analytics dashboard"""
    try:
        analytics = get_analytics_data()
        recent_results = get_recent_results(20)
        return render_template('enhanced_index.html', 
                             analytics=analytics, 
                             results=recent_results, 
                             sets=SETS)
    except Exception as e:
        logger.error(f"Error loading index page: {e}")
        return render_template('enhanced_index.html', 
                             analytics={}, 
                             results=[], 
                             sets=SETS, 
                             error=str(e))

@app.route('/analytics')
def analytics_dashboard():
    """Dedicated analytics dashboard"""
    try:
        analytics = get_analytics_data(30)  # Last 30 days
        charts = generate_analytics_charts()
        return render_template('analytics.html', 
                             analytics=analytics, 
                             charts=charts)
    except Exception as e:
        logger.error(f"Analytics error: {e}")
        return render_template('analytics.html', 
                             analytics={}, 
                             charts={}, 
                             error=str(e))

@app.route('/upload', methods=['POST'])
def upload_and_grade():
    """Enhanced upload handler with detailed processing"""
    if 'files[]' not in request.files:
        return jsonify({'error': 'No file part'}), 400
    
    files = request.files.getlist('files[]')
    set_id = request.form.get('set_id', 'A')
    batch_id = str(uuid.uuid4())
    
    if not omr:
        return jsonify({'error': 'OMR processor not available'}), 500
    
    processed_results = []
    errors = []
    
    for file_idx, file in enumerate(files):
        if file.filename == '':
            continue
            
        try:
            filename = secure_filename(file.filename)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            unique_filename = f"{timestamp}_{file_idx}_{filename}"
            saved_path = os.path.join(app.config['UPLOAD_FOLDER'], unique_filename)
            
            file.save(saved_path)
            
            # Process with enhanced scoring
            start_time = datetime.now()
            debug_path = saved_path + '.debug.jpg'
            
            if hasattr(omr, 'score_sheet_enhanced'):
                result = omr.score_sheet_enhanced(saved_path, set_id, debug_out=debug_path)
            else:
                result = omr.score_sheet(saved_path, set_id)
                debug_path = None
            
            processing_time = (datetime.now() - start_time).total_seconds()
            
            # Prepare result data
            result_data = {
                'batch_id': batch_id,
                'student_id': f"STU_{timestamp}_{file_idx:03d}",
                'filename': filename,
                'set_id': set_id,
                'image_path': saved_path,
                'debug_image_path': debug_path,
                'processing_time': processing_time,
                **result
            }
            
            # Save to database
            result_id = save_result_to_db(result_data)
            if result_id:
                result_data['id'] = result_id
                processed_results.append(result_data)
            
        except Exception as e:
            error_msg = f"Error processing {filename}: {str(e)}"
            logger.error(error_msg)
            errors.append(error_msg)
            
            # Save error to database
            error_data = {
                'batch_id': batch_id,
                'filename': filename,
                'set_id': set_id,
                'error': str(e),
                'processing_time': 0
            }
            save_result_to_db(error_data)
    
    response = {
        'success': True,
        'batch_id': batch_id,
        'processed': len(processed_results),
        'total_files': len(files),
        'errors': errors,
        'results_summary': {
            'avg_accuracy': np.mean([r['accuracy_percentage'] for r in processed_results if 'accuracy_percentage' in r]),
            'total_multi_marks': sum(r.get('multi_marks', 0) for r in processed_results),
            'total_blanks': sum(r.get('blank_answers', 0) for r in processed_results)
        } if processed_results else {}
    }
    
    return jsonify(response)

@app.route('/capture', methods=['POST'])
def capture_from_camera():
    """Enhanced camera capture with quality assessment"""
    try:
        data = request.get_json()
        image_data = data.get('image')
        set_id = data.get('set_id', 'A')
        
        if not image_data:
            return jsonify({'error': 'No image data provided'}), 400
        
        # Decode base64 image
        image_data = image_data.split(',')[1] if ',' in image_data else image_data
        image_bytes = base64.b64decode(image_data)
        
        # Convert to OpenCV format
        nparr = np.frombuffer(image_bytes, np.uint8)
        img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        
        if img is None:
            return jsonify({'error': 'Invalid image data'}), 400
        
        # Quality pre-check
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        brightness = np.mean(gray)
        blur_score = cv2.Laplacian(gray, cv2.CV_64F).var()
        
        quality_warnings = []
        if brightness < 80:
            quality_warnings.append("Image appears too dark")
        elif brightness > 180:
            quality_warnings.append("Image appears too bright")
        
        if blur_score < 100:
            quality_warnings.append("Image appears blurry")
        
        # Save captured image
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"camera_capture_{timestamp}.jpg"
        saved_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        debug_path = saved_path + '.debug.jpg'
        
        cv2.imwrite(saved_path, img)
        
        # Process the image
        start_time = datetime.now()
        
        if hasattr(omr, 'score_sheet_enhanced'):
            result = omr.score_sheet_enhanced(saved_path, set_id, debug_out=debug_path)
        else:
            result = omr.score_sheet(saved_path, set_id)
            debug_path = None
        
        processing_time = (datetime.now() - start_time).total_seconds()
        
        # Prepare result data
        result_data = {
            'student_id': f"CAM_{timestamp}",
            'filename': filename,
            'set_id': set_id,
            'image_path': saved_path,
            'debug_image_path': debug_path,
            'processing_time': processing_time,
            'quality_warnings': quality_warnings,
            **result
        }
        
        # Save to database
        result_id = save_result_to_db(result_data)
        
        return jsonify({
            'success': True,
            'result_id': result_id,
            'result': result_data,
            'quality_warnings': quality_warnings
        })
        
    except Exception as e:
        logger.error(f"Camera capture error: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/analytics')
def get_analytics_api():
    """API endpoint for analytics data"""
    try:
        days = request.args.get('days', 7, type=int)
        analytics = get_analytics_data(days)
        return jsonify(analytics)
    except Exception as e:
        logger.error(f"Analytics API error: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/export/excel')
def export_excel():
    """Export detailed results to Excel"""
    try:
        days = request.args.get('days', 30, type=int)
        results = get_recent_results(1000, days)  # Get more results
        
        # Create Excel file
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        excel_filename = f"omr_results_detailed_{timestamp}.xlsx"
        excel_path = os.path.join(REPORTS_FOLDER, excel_filename)
        
        with pd.ExcelWriter(excel_path, engine='openpyxl') as writer:
            # Summary sheet
            summary_data = []
            for result in results:
                if not result.get('error'):
                    summary_data.append({
                        'Student_ID': result.get('student_id', 'N/A'),
                        'Filename': result['filename'],
                        'Set_ID': result['set_id'],
                        'Total_Score': result['total_score'],
                        'Total_Questions': result['total_questions'],
                        'Accuracy_Percentage': result['accuracy_percentage'],
                        'Multi_Marks': result['multi_marks'],
                        'Blank_Answers': result['blank_answers'],
                        'Processing_Time_Seconds': result.get('processing_time', 0),
                        'Created_At': result['created_at']
                    })
            
            if summary_data:
                summary_df = pd.DataFrame(summary_data)
                summary_df.to_excel(writer, sheet_name='Summary', index=False)
            
            # Subject-wise performance
            subject_data = []
            for result in results:
                if not result.get('error') and result.get('subject_scores'):
                    try:
                        subject_scores = json.loads(result['subject_scores']) if isinstance(result['subject_scores'], str) else result['subject_scores']
                        for subject, scores in subject_scores.items():
                            subject_data.append({
                                'Student_ID': result.get('student_id', 'N/A'),
                                'Set_ID': result['set_id'],
                                'Subject': scores.get('display_name', subject),
                                'Score': scores['score'],
                                'Total': scores['total'],
                                'Percentage': scores['percentage']
                            })
                    except (json.JSONDecodeError, KeyError) as e:
                        logger.warning(f"Error parsing subject scores for result {result.get('id', 'unknown')}: {e}")
                        continue
            
            if subject_data:
                subject_df = pd.DataFrame(subject_data)
                subject_df.to_excel(writer, sheet_name='Subject_Scores', index=False)
            
            # Analytics summary
            analytics = get_analytics_data(days)
            if analytics['subjects']:
                analytics_df = pd.DataFrame(analytics['subjects'])
                analytics_df.to_excel(writer, sheet_name='Analytics_Summary', index=False)
        
        return send_file(excel_path, as_attachment=True, download_name=excel_filename)
        
    except Exception as e:
        logger.error(f"Excel export error: {e}")
        return jsonify({'error': str(e)}), 500

def get_recent_results(limit=50, days=None):
    """Get recent results with optional date filtering"""
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    
    query = '''
        SELECT id, student_id, filename, set_id, total_score, total_questions, accuracy_percentage,
               multi_marks, blank_answers, subject_scores, quality_metrics, processing_time,
               created_at, error_message, debug_image_path
        FROM results
    '''
    
    params = []
    if days:
        query += ' WHERE created_at >= ?'
        params.append((datetime.now() - timedelta(days=days)).isoformat())
    
    query += ' ORDER BY created_at DESC LIMIT ?'
    params.append(limit)
    
    cursor.execute(query, params)
    
    results = []
    for row in cursor.fetchall():
        result = {
            'id': row[0],
            'student_id': row[1],
            'filename': row[2],
            'set_id': row[3],
            'total_score': row[4],
            'total_questions': row[5],
            'accuracy_percentage': row[6],
            'multi_marks': row[7],
            'blank_answers': row[8],
            'subject_scores': row[9],
            'quality_metrics': row[10],
            'processing_time': row[11],
            'created_at': row[12],
            'error': row[13],
            'debug_image_path': row[14]
        }
        results.append(result)
    
    conn.close()
    return results

@app.route('/result/<result_id>')
def view_detailed_result(result_id):
    """View detailed result with analytics"""
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    
    # Get main result
    cursor.execute('SELECT * FROM results WHERE id = ?', (result_id,))
    result_row = cursor.fetchone()
    
    if not result_row:
        return "Result not found", 404
    
    # Get detailed answers
    cursor.execute('''
        SELECT * FROM detailed_answers 
        WHERE result_id = ? 
        ORDER BY question_number
    ''', (result_id,))
    
    answers = cursor.fetchall()
    conn.close()
    
    # Parse JSON fields
    subject_scores = {}
    quality_metrics = {}
    try:
        if result_row[9]:  # subject_scores column
            subject_scores = json.loads(result_row[9])
        if result_row[10]:  # quality_metrics column
            quality_metrics = json.loads(result_row[10])
    except json.JSONDecodeError:
        pass
    
    return render_template('result_detail.html', 
                         result=result_row, 
                         answers=answers,
                         subject_scores=subject_scores,
                         quality_metrics=quality_metrics)

@app.route('/debug_image/<result_id>')
def serve_debug_image(result_id):
    """Serve debug overlay image"""
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    
    cursor.execute('SELECT debug_image_path FROM results WHERE id = ?', (result_id,))
    result = cursor.fetchone()
    conn.close()
    
    if result and result[0] and os.path.exists(result[0]):
        return send_file(result[0])
    else:
        return "Debug image not found", 404

@app.route('/clear_results', methods=['POST'])
def clear_results():
    """Clear all results with confirmation"""
    try:
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        cursor.execute('DELETE FROM detailed_answers')
        cursor.execute('DELETE FROM results')
        cursor.execute('DELETE FROM analytics_summary')
        
        conn.commit()
        conn.close()
        
        # Clean up generated charts
        for chart_file in os.listdir(REPORTS_FOLDER):
            if chart_file.endswith('.png'):
                try:
                    os.remove(os.path.join(REPORTS_FOLDER, chart_file))
                except:
                    pass
        
        return jsonify({'success': True, 'message': 'All results cleared successfully'})
        
    except Exception as e:
        logger.error(f"Clear results error: {e}")
        return jsonify({'error': str(e)}), 500

# Error handlers
@app.errorhandler(413)
def too_large(e):
    return jsonify({'error': 'File too large. Maximum size is 16MB.'}), 413

@app.errorhandler(500)
def internal_error(e):
    logger.error(f"Internal server error: {e}")
    return jsonify({'error': 'Internal server error. Please try again.'}), 500

if __name__ == '__main__':
    print("🚀 Starting Enhanced OMR Web Application...")
    print(f"📁 Upload folder: {UPLOAD_FOLDER}")
    print(f"🗄️  Database: {DATABASE_PATH}")
    print(f"📊 Reports folder: {REPORTS_FOLDER}")
    print(f"📋 Available sets: {SETS}")
    
    # Use PORT environment variable or default to 8501
    port = int(os.environ.get('PORT', 8501))
    print(f"🌐 Starting server on port: {port}")
    
    app.run(debug=True, host='0.0.0.0', port=port, threaded=True)