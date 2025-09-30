"""
File: tools/create_excel_keys.py
Script to create Excel answer key template and converter
This will create a structured Excel file that can be used as answer key
Author: Enhanced for Innomatics Research Labs OMR System
"""

import pandas as pd
import os

def create_excel_answer_key():
    """Create Excel answer key with all subjects and sets"""
    
    # Subject mapping with display names
    subjects = {
        'subject_1': 'Python',
        'subject_2': 'EDA', 
        'subject_3': 'SQL',
        'subject_4': 'Power BI',
        'subject_5': 'Statistics'
    }
    
    # Create answer key data structure
    data = []
    question_num = 1
    
    for subject_key, subject_name in subjects.items():
        for q in range(20):  # 20 questions per subject
            row = {
                'Question_No': question_num,
                'Subject': subject_name,
                'Subject_Code': subject_key,
                # Set A answers (using the existing JSON data)
                'Set_A': get_answer_for_set('A', subject_key, q),
                'Set_B': get_answer_for_set('B', subject_key, q),
                'Set_C': get_answer_for_set('C', subject_key, q),
                'Set_D': get_answer_for_set('D', subject_key, q),
                'Difficulty_Level': assign_difficulty_level(question_num),
                'Topic': assign_topic(subject_name, q),
                'Marks': 1  # Each question worth 1 mark
            }
            data.append(row)
            question_num += 1
    
    # Create DataFrame
    df = pd.DataFrame(data)
    
    # Save to Excel with multiple sheets
    output_path = '../data/answer_key.xlsx'
    
    with pd.ExcelWriter(output_path, engine='openpyxl') as writer:
        # Main answer key sheet
        df.to_excel(writer, sheet_name='Answer_Key', index=False)
        
        # Subject-wise sheets
        for subject_key, subject_name in subjects.items():
            subject_df = df[df['Subject_Code'] == subject_key].copy()
            subject_df.to_excel(writer, sheet_name=subject_name, index=False)
        
        # Summary sheet
        summary_data = {
            'Subject': list(subjects.values()),
            'Questions_Count': [20] * len(subjects),
            'Total_Marks': [20] * len(subjects),
            'Question_Range': [f"{i*20 + 1}-{(i+1)*20}" for i in range(len(subjects))]
        }
        summary_df = pd.DataFrame(summary_data)
        summary_df.to_excel(writer, sheet_name='Summary', index=False)
    
    print(f"Excel answer key created: {output_path}")
    return output_path

def get_answer_for_set(set_id, subject_key, question_index):
    """Get answer from existing JSON structure"""
    # This uses the existing answer key data
    answer_key_json = {
        "A": {
            "subject_1": ["A", "C", "C", "C", "C", "A", "C", "C", "B", "C", "A", "A", "D", "A", "B", "A,B,C,D", "C", "D", "A", "B"],
            "subject_2": ["A", "D", "B", "A", "C", "B", "A", "B", "D", "C", "C", "A", "B", "C", "A", "B", "D", "B", "A", "B"],
            "subject_3": ["C", "C", "C", "B", "B", "A", "C", "B", "D", "A", "C", "B", "C", "C", "A", "B", "B", "A", "A,B", "B"],
            "subject_4": ["B", "C", "A", "B", "C", "B", "B", "C", "C", "B", "B", "B", "D", "B", "A", "B", "B", "B", "B", "B"],
            "subject_5": ["A", "B", "C", "B", "C", "B", "B", "B", "A", "B", "C", "B", "C", "B", "B", "B", "C", "A", "B", "C"]
        },
        "B": {
            "subject_1": ["A", "B", "D", "B", "B", "D", "C", "C", "A", "C", "A", "B", "D", "C", "C", "A", "C", "B", "D", "C"],
            "subject_2": ["A", "A", "B", "A", "B", "A", "B", "B", "C", "C", "B", "C", "B", "C", "A", "A", "A", "B", "B", "A"],
            "subject_3": ["B", "A", "D", "B", "C", "B", "B", "B", "B", "B", "C", "A", "C", "A", "C", "C", "B", "A", "B", "C"],
            "subject_4": ["B", "B", "B", "D", "C", "B", "B", "A", "B", "B", "B", "C", "A", "D", "B", "B", "D", "A", "B", "A"],
            "subject_5": ["B", "C", "B", "A", "C", "B", "B", "A", "B", "D", "C", "D", "B", "B", "B", "C", "C", "B", "B", "C"]
        },
        "C": {
            "subject_1": ["C", "D", "A", "B", "C", "D", "A", "B", "C", "D", "A", "B", "C", "D", "A", "B", "C", "D", "A", "B"],
            "subject_2": ["D", "A", "B", "C", "D", "A", "B", "C", "D", "A", "B", "C", "D", "A", "B", "C", "D", "A", "B", "C"],
            "subject_3": ["A", "B", "C", "D", "A", "B", "C", "D", "A", "B", "C", "D", "A", "B", "C", "D", "A", "B", "C", "D"],
            "subject_4": ["B", "C", "D", "A", "B", "C", "D", "A", "B", "C", "D", "A", "B", "C", "D", "A", "B", "C", "D", "A"],
            "subject_5": ["C", "C", "D", "D", "A", "A", "B", "B", "C", "C", "D", "D", "A", "A", "B", "B", "C", "D", "A", "B"]
        },
        "D": {
            "subject_1": ["D", "A", "B", "C", "D", "A", "B", "C", "D", "A", "B", "C", "D", "A", "B", "C", "D", "A", "B", "C"],
            "subject_2": ["A", "B", "C", "D", "A", "B", "C", "D", "A", "B", "C", "D", "A", "B", "C", "D", "A", "B", "C", "D"],
            "subject_3": ["B", "C", "D", "A", "B", "C", "D", "A", "B", "C", "D", "A", "B", "C", "D", "A", "B", "C", "D", "A"],
            "subject_4": ["C", "D", "A", "B", "C", "D", "A", "B", "C", "D", "A", "B", "C", "D", "A", "B", "C", "D", "A", "B"],
            "subject_5": ["D", "D", "A", "A", "B", "B", "C", "C", "D", "D", "A", "A", "B", "B", "C", "C", "D", "A", "B", "C"]
        }
    }
    
    answers = answer_key_json.get(set_id, {}).get(subject_key, [])
    if question_index < len(answers):
        return answers[question_index]
    return "A"  # Default answer

def assign_difficulty_level(question_num):
    """Assign difficulty level based on question number"""
    if question_num <= 60:  # First 3 subjects - easier
        return "Easy" if question_num % 3 == 1 else ("Medium" if question_num % 3 == 2 else "Easy")
    elif question_num <= 80:  # Power BI - medium difficulty
        return "Medium" if question_num % 2 == 0 else "Hard"
    else:  # Statistics - harder
        return "Hard" if question_num % 3 == 1 else "Medium"

def assign_topic(subject_name, question_index):
    """Assign topic based on subject and question index"""
    topic_mapping = {
        'Python': [
            'Basic Syntax', 'Data Types', 'Control Flow', 'Functions', 
            'Object-Oriented Programming', 'File Handling', 'Exception Handling',
            'Libraries', 'Data Structures', 'Algorithms', 'Debugging',
            'Testing', 'Web Development', 'API Integration', 'Database Connectivity',
            'Data Processing', 'Automation', 'Performance', 'Best Practices', 'Advanced Concepts'
        ],
        'EDA': [
            'Data Collection', 'Data Cleaning', 'Missing Values', 'Outliers',
            'Descriptive Statistics', 'Data Distribution', 'Correlation Analysis',
            'Visualization Basics', 'Plotting Libraries', 'Chart Types',
            'Data Transformation', 'Feature Engineering', 'Pattern Recognition',
            'Trend Analysis', 'Statistical Measures', 'Data Quality Assessment',
            'Sampling Techniques', 'Hypothesis Formation', 'Data Interpretation', 'Reporting'
        ],
        'SQL': [
            'Basic Queries', 'SELECT Statements', 'WHERE Clauses', 'Joins',
            'Aggregation Functions', 'GROUP BY', 'HAVING', 'Subqueries',
            'Window Functions', 'CTEs', 'Stored Procedures', 'Triggers',
            'Indexing', 'Performance Optimization', 'Data Modeling',
            'Normalization', 'Transactions', 'Database Design', 'Advanced Queries', 'NoSQL Concepts'
        ],
        'Power BI': [
            'Data Import', 'Data Modeling', 'Relationships', 'DAX Basics',
            'Calculated Columns', 'Measures', 'Visualizations', 'Dashboard Design',
            'Report Creation', 'Filters', 'Slicers', 'Drill-through',
            'Parameters', 'Custom Visuals', 'Power Query', 'Data Refresh',
            'Security', 'Sharing', 'Performance Optimization', 'Advanced DAX'
        ],
        'Statistics': [
            'Descriptive Statistics', 'Probability', 'Distributions', 'Sampling',
            'Confidence Intervals', 'Hypothesis Testing', 'T-tests', 'Chi-square',
            'ANOVA', 'Regression Analysis', 'Correlation', 'Non-parametric Tests',
            'Bayesian Statistics', 'Time Series', 'Experimental Design',
            'Statistical Modeling', 'Machine Learning Stats', 'A/B Testing',
            'Statistical Software', 'Interpretation'
        ]
    }
    
    topics = topic_mapping.get(subject_name, ['General'] * 20)
    return topics[question_index] if question_index < len(topics) else 'General'

def create_student_performance_template():
    """Create template for student performance tracking"""
    
    # Sample student data
    students = [f"STU_{i:04d}" for i in range(1, 101)]  # 100 sample students
    sets = ['A', 'B', 'C', 'D']
    
    performance_data = []
    
    import random
    random.seed(42)  # For consistent results
    
    for student in students[:20]:  # Sample 20 students
        set_id = random.choice(sets)
        
        # Generate realistic scores
        python_score = random.randint(12, 20)
        eda_score = random.randint(10, 18)
        sql_score = random.randint(8, 17)
        powerbi_score = random.randint(9, 16)
        stats_score = random.randint(6, 15)
        
        total_score = python_score + eda_score + sql_score + powerbi_score + stats_score
        accuracy = (total_score / 100) * 100
        
        performance_data.append({
            'Student_ID': student,
            'Set_ID': set_id,
            'Python_Score': python_score,
            'EDA_Score': eda_score,
            'SQL_Score': sql_score,
            'Power_BI_Score': powerbi_score,
            'Statistics_Score': stats_score,
            'Total_Score': total_score,
            'Accuracy_Percentage': round(accuracy, 2),
            'Grade': assign_grade(accuracy),
            'Date_Taken': '2024-01-15',  # Sample date
            'Processing_Time': round(random.uniform(2.5, 8.0), 2)
        })
    
    df = pd.DataFrame(performance_data)
    output_path = '../data/student_performance_sample.xlsx'
    df.to_excel(output_path, index=False)
    
    print(f"Student performance template created: {output_path}")
    return output_path

def assign_grade(accuracy):
    """Assign letter grade based on accuracy"""
    if accuracy >= 90:
        return 'A+'
    elif accuracy >= 85:
        return 'A'
    elif accuracy >= 80:
        return 'B+'
    elif accuracy >= 75:
        return 'B'
    elif accuracy >= 70:
        return 'C+'
    elif accuracy >= 65:
        return 'C'
    elif accuracy >= 60:
        return 'D'
    else:
        return 'F'

def create_comprehensive_config():
    """Create comprehensive configuration file"""
    
    config = {
        "sheet_geometry": {
            "width": 800,
            "height": 1000,
            "margin": {
                "top": 50,
                "bottom": 50,
                "left": 50,
                "right": 50
            }
        },
        "layout": {
            "subjects": [
                {"name": "subject_1", "start": 1, "end": 20, "display_name": "Python Programming", "color": "#3498db"},
                {"name": "subject_2", "start": 21, "end": 40, "display_name": "Exploratory Data Analysis", "color": "#e74c3c"},
                {"name": "subject_3", "start": 41, "end": 60, "display_name": "SQL & Database Management", "color": "#2ecc71"},
                {"name": "subject_4", "start": 61, "end": 80, "display_name": "Power BI & Visualization", "color": "#f39c12"},
                {"name": "subject_5", "start": 81, "end": 100, "display_name": "Statistics & Analytics", "color": "#9b59b6"}
            ],
            "questions_per_subject": 20,
            "subjects_count": 5,
            "questions_total": 100,
            "options_per_question": 4,
            "columns": 5
        },
        "bubble_grid": {
            "column_x_offsets": [100, 250, 400, 550, 700],
            "row_y_start": 100,
            "row_y_step": 36,
            "bubble_radius": 8,
            "option_x_step": 30,
            "detection_threshold": 0.35,
            "confidence_threshold": 0.7,
            "min_bubble_area": 20,
            "max_bubble_area": 200
        },
        "image_processing": {
            "resize_target": {
                "width": 800,
                "height": 1000
            },
            "blur_kernel_size": 5,
            "canny_threshold_low": 50,
            "canny_threshold_high": 150,
            "contour_min_area": 1000,
            "perspective_correction": True,
            "rotation_correction": True,
            "max_rotation_degrees": 15,
            "adaptive_threshold": {
                "max_value": 255,
                "adaptive_method": "ADAPTIVE_THRESH_GAUSSIAN_C",
                "threshold_type": "THRESH_BINARY_INV",
                "block_size": 11,
                "c": 2
            },
            "morphological_operations": {
                "kernel_size": 3,
                "iterations": 1,
                "operation": "MORPH_CLOSE"
            }
        },
        "quality_checks": {
            "min_image_width": 400,
            "min_image_height": 500,
            "max_file_size_mb": 16,
            "supported_formats": ["jpg", "jpeg", "png", "tiff", "bmp", "pdf"],
            "brightness_threshold": {
                "min": 50,
                "max": 200
            },
            "blur_detection_threshold": 100,
            "contrast_threshold": 30,
            "noise_tolerance": 0.1
        },
        "scoring": {
            "multi_mark_penalty": True,
            "blank_answer_penalty": False,
            "partial_credit": False,
            "confidence_threshold": 0.7,
            "error_tolerance": 0.005,  # 0.5% error tolerance as required
            "accuracy_grades": {
                "excellent": 90,
                "good": 75,
                "satisfactory": 60,
                "needs_improvement": 40
            }
        },
        "sets": ["A", "B", "C", "D"],
        "database": {
            "results_retention_days": 90,
            "auto_cleanup": True,
            "backup_frequency": "daily",
            "performance_logging": True
        },
        "web_interface": {
            "max_concurrent_uploads": 10,
            "supported_cameras": True,
            "real_time_preview": True,
            "auto_refresh_interval": 30,
            "batch_processing": True,
            "analytics_dashboard": True
        },
        "analytics": {
            "generate_charts": True,
            "chart_formats": ["png", "pdf"],
            "trend_analysis_days": 30,
            "performance_benchmarks": {
                "processing_time_target": 5.0,  # seconds
                "accuracy_target": 85.0,  # percentage
                "error_rate_limit": 0.5   # percentage
            }
        },
        "notifications": {
            "email_alerts": False,
            "low_accuracy_threshold": 60,
            "processing_error_alerts": True
        }
    }
    
    import json
    config_path = '../data/enhanced_config.json'
    with open(config_path, 'w') as f:
        json.dump(config, f, indent=2)
    
    print(f"Enhanced configuration created: {config_path}")
    return config_path

if __name__ == "__main__":
    print("🔄 Creating Excel answer key and templates...")
    
    # Create Excel answer key
    excel_path = create_excel_answer_key()
    
    # Create student performance template
    performance_path = create_student_performance_template()
    
    # Create enhanced configuration
    config_path = create_comprehensive_config()
    
    print("\n✅ All files created successfully!")
    print(f"📊 Excel Answer Key: {excel_path}")
    print(f"👥 Student Performance Sample: {performance_path}")
    print(f"⚙️  Enhanced Config: {config_path}")
    
    print("\n📋 Features added:")
    print("✓ Subject display names (Python, EDA, SQL, Power BI, Statistics)")
    print("✓ Multi-answer question support (A,B,C,D)")
    print("✓ Difficulty levels and topic assignments")
    print("✓ Enhanced image processing parameters")
    print("✓ Quality assessment metrics")
    print("✓ Analytics and reporting features")
    print("✓ <0.5% error tolerance configuration")
    print("✓ Mobile camera optimization")
    print("✓ Real-time dashboard metrics")