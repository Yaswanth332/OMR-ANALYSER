"""
File: omr_engine/enhanced_omr_core.py
Enhanced OMR Core Engine
Handles image preprocessing, bubble detection, answer extraction, scoring, and overlays.
Supports multiple sheet versions/sets and Excel answer key integration.
Author: Enhanced for Innomatics Research Labs OMR System
"""
import cv2
import numpy as np
import json
import os
import pandas as pd
from typing import List, Dict, Tuple, Any, Optional
import math
from datetime import datetime
import logging

class EnhancedOMRProcessor:
    def __init__(self, answer_key_path: str, config_path: str):
        self.config = self._load_json(config_path)
        self.answer_key = self._load_answer_key(answer_key_path)
        self.setup_logging()
        
    def setup_logging(self):
        """Setup logging for the processor"""
        logging.basicConfig(level=logging.INFO)
        self.logger = logging.getLogger(__name__)
        
    def _load_json(self, path: str) -> dict:
        """Load JSON configuration file"""
        with open(path, 'r') as f:
            return json.load(f)
    
    def _load_answer_key(self, path: str) -> dict:
        """Load answer key from JSON or Excel file"""
        if path.endswith('.xlsx') or path.endswith('.xls'):
            return self._load_excel_answer_key(path)
        else:
            return self._load_json(path)
    
    def _load_excel_answer_key(self, path: str) -> dict:
        """Load answer key from Excel file"""
        try:
            # Read all sheets from Excel file
            excel_file = pd.ExcelFile(path)
            answer_key = {}
            
            for sheet_name in excel_file.sheet_names:
                df = pd.read_excel(path, sheet_name=sheet_name)
                
                # Assume format: Question_No | Subject | Set_A | Set_B | Set_C | Set_D
                set_data = {}
                
                for set_col in ['Set_A', 'Set_B', 'Set_C', 'Set_D']:
                    if set_col in df.columns:
                        set_id = set_col.split('_')[1]  # Extract A, B, C, D
                        set_data[set_id] = {}
                        
                        # Group by subject
                        for subject in df['Subject'].unique():
                            subject_data = df[df['Subject'] == subject]
                            answers = subject_data[set_col].tolist()
                            # Clean answers and handle NaN values
                            answers = [str(ans).strip() if pd.notna(ans) else 'A' for ans in answers]
                            set_data[set_id][f"subject_{list(df['Subject'].unique()).index(subject) + 1}"] = answers
                
                answer_key.update(set_data)
                
            return answer_key
            
        except Exception as e:
            self.logger.error(f"Error loading Excel answer key: {e}")
            # Fallback to JSON format
            return self._load_json(path)

    def load_image(self, path: str) -> np.ndarray:
        """Load and validate image"""
        img = cv2.imread(path)
        if img is None:
            raise FileNotFoundError(f"Image not found or invalid: {path}")
        
        # Quality checks
        if img.shape[0] < self.config['quality_checks']['min_image_height'] or \
           img.shape[1] < self.config['quality_checks']['min_image_width']:
            raise ValueError("Image resolution too low for accurate processing")
            
        return img

    def preprocess(self, img: np.ndarray) -> Tuple[np.ndarray, dict]:
        """Enhanced preprocessing with quality metrics"""
        quality_metrics = {}
        
        # Convert to grayscale
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        
        # Brightness analysis
        brightness = np.mean(gray)
        quality_metrics['brightness'] = brightness
        
        # Blur detection using Laplacian variance
        blur_score = cv2.Laplacian(gray, cv2.CV_64F).var()
        quality_metrics['blur_score'] = blur_score
        
        # Adaptive histogram equalization if needed
        if brightness < self.config['quality_checks']['brightness_threshold']['min']:
            clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8,8))
            gray = clahe.apply(gray)
            quality_metrics['enhanced'] = True
        
        # Gaussian blur for noise reduction
        blur_size = self.config['image_processing']['blur_kernel_size']
        blurred = cv2.GaussianBlur(gray, (blur_size, blur_size), 0)
        
        return blurred, quality_metrics

    def find_sheet_contour(self, img: np.ndarray) -> Optional[np.ndarray]:
        """Find sheet contour with enhanced detection"""
        # Edge detection
        low_thresh = self.config['image_processing']['canny_threshold_low']
        high_thresh = self.config['image_processing']['canny_threshold_high']
        edged = cv2.Canny(img, low_thresh, high_thresh)
        
        # Morphological operations to close gaps
        kernel = np.ones((3,3), np.uint8)
        edged = cv2.morphologyEx(edged, cv2.MORPH_CLOSE, kernel)
        
        # Find contours
        contours, _ = cv2.findContours(edged.copy(), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        
        if not contours:
            return None
            
        # Sort by area and find the largest rectangular contour
        contours = sorted(contours, key=cv2.contourArea, reverse=True)
        
        for cnt in contours[:10]:  # Check top 10 largest contours
            if cv2.contourArea(cnt) < self.config['image_processing']['contour_min_area']:
                continue
                
            peri = cv2.arcLength(cnt, True)
            approx = cv2.approxPolyDP(cnt, 0.02 * peri, True)
            
            if len(approx) == 4:
                return approx
                
        return None

    def four_point_transform(self, image: np.ndarray, pts: np.ndarray) -> np.ndarray:
        """Perspective correction with improved corner detection"""
        rect = pts.reshape(4, 2).astype(np.float32)
        
        # Order points: top-left, top-right, bottom-right, bottom-left
        s = rect.sum(axis=1)
        diff = np.diff(rect, axis=1)
        
        tl = rect[np.argmin(s)]
        br = rect[np.argmax(s)]
        tr = rect[np.argmin(diff)]
        bl = rect[np.argmax(diff)]
        
        ordered_rect = np.array([tl, tr, br, bl], dtype="float32")
        
        # Calculate target dimensions
        widthA = np.linalg.norm(br - bl)
        widthB = np.linalg.norm(tr - tl)
        maxWidth = max(int(widthA), int(widthB))
        
        heightA = np.linalg.norm(tr - br)
        heightB = np.linalg.norm(tl - bl)
        maxHeight = max(int(heightA), int(heightB))
        
        # Use config dimensions if available
        target_width = self.config['sheet_geometry']['width']
        target_height = self.config['sheet_geometry']['height']
        
        dst = np.array([
            [0, 0],
            [target_width - 1, 0],
            [target_width - 1, target_height - 1],
            [0, target_height - 1]
        ], dtype="float32")
        
        # Perspective transformation
        M = cv2.getPerspectiveTransform(ordered_rect, dst)
        warped = cv2.warpPerspective(image, M, (target_width, target_height))
        
        return warped

    def detect_bubbles(self, warped_image: np.ndarray) -> Dict[int, Dict[str, Any]]:
        """Enhanced bubble detection with confidence scoring"""
        grid_config = self.config['bubble_grid']
        layout = self.config['layout']
        
        # Convert to grayscale if needed
        if len(warped_image.shape) == 3:
            gray = cv2.cvtColor(warped_image, cv2.COLOR_BGR2GRAY)
        else:
            gray = warped_image
            
        # Adaptive thresholding
        adaptive_config = self.config['image_processing']['adaptive_threshold']
        thresh = cv2.adaptiveThreshold(
            gray,
            adaptive_config['max_value'],
            getattr(cv2, adaptive_config['adaptive_method']),
            getattr(cv2, adaptive_config['threshold_type']),
            adaptive_config['block_size'],
            adaptive_config['c']
        )
        
        detected_answers = {}
        options = ['A', 'B', 'C', 'D']
        
        question_num = 1
        for col_idx, x_offset in enumerate(grid_config['column_x_offsets']):
            for row_idx in range(layout['questions_per_subject']):
                y_pos = grid_config['row_y_start'] + (row_idx * grid_config['row_y_step'])
                
                # Analyze each option bubble
                option_scores = {}
                for opt_idx, option in enumerate(options):
                    bubble_x = x_offset + (opt_idx * grid_config['option_x_step'])
                    bubble_y = y_pos
                    
                    # Create circular mask for bubble area
                    mask = np.zeros(thresh.shape, dtype=np.uint8)
                    cv2.circle(mask, (bubble_x, bubble_y), grid_config['bubble_radius'], 255, -1)
                    
                    # Calculate fill ratio
                    masked = cv2.bitwise_and(thresh, thresh, mask=mask)
                    total_pixels = cv2.countNonZero(mask)
                    filled_pixels = cv2.countNonZero(masked)
                    fill_ratio = filled_pixels / max(total_pixels, 1)
                    
                    option_scores[option] = fill_ratio
                
                # Determine marked answer based on highest fill ratio
                max_option = max(option_scores.keys(), key=lambda x: option_scores[x])
                max_score = option_scores[max_option]
                confidence = max_score
                
                # Check for multi-marks (multiple high scores)
                high_scores = [opt for opt, score in option_scores.items() 
                              if score > grid_config['detection_threshold']]
                
                is_multi_mark = len(high_scores) > 1
                is_blank = max_score < grid_config['detection_threshold']
                
                detected_answers[question_num] = {
                    'marked': None if is_blank else (None if is_multi_mark else max_option),
                    'confidence': confidence,
                    'option_scores': option_scores,
                    'is_multi_mark': is_multi_mark,
                    'is_blank': is_blank,
                    'subject_index': col_idx
                }
                
                question_num += 1
                
        return detected_answers

    def score_sheet_enhanced(self, image_path: str, set_id: str, debug_out: str = None) -> Dict[str, Any]:
        """Enhanced scoring with detailed analysis"""
        start_time = datetime.now()
        
        try:
            # Load and preprocess image
            img = self.load_image(image_path)
            preprocessed, quality_metrics = self.preprocess(img)
            
            # Find sheet contour
            sheet_contour = self.find_sheet_contour(preprocessed)
            if sheet_contour is None:
                raise ValueError("Could not detect sheet boundaries. Please ensure good lighting and clear sheet edges.")
            
            # Perspective correction
            warped = self.four_point_transform(img, sheet_contour)
            
            # Detect bubbles
            detected_answers = self.detect_bubbles(warped)
            
            # Score against answer key
            results = self._calculate_scores(detected_answers, set_id)
            
            # Add quality metrics
            results['quality_metrics'] = quality_metrics
            results['processing_time'] = (datetime.now() - start_time).total_seconds()
            
            # Generate debug output if requested
            if debug_out:
                self._create_debug_overlay(warped, detected_answers, results, debug_out)
                
            return results
            
        except Exception as e:
            self.logger.error(f"Error processing sheet {image_path}: {e}")
            return {
                'error': str(e),
                'processing_time': (datetime.now() - start_time).total_seconds(),
                'quality_metrics': {}
            }

    def _calculate_scores(self, detected_answers: Dict[int, Dict[str, Any]], set_id: str) -> Dict[str, Any]:
        """Calculate detailed scores with subject-wise breakdown"""
        if set_id not in self.answer_key:
            raise ValueError(f"Answer key for set {set_id} not found")
            
        key = self.answer_key[set_id]
        layout = self.config['layout']
        
        # Initialize results
        subject_scores = {}
        detailed_answers = []
        total_correct = 0
        multi_marks = 0
        blank_answers = 0
        
        # Process each subject
        for subject_info in layout['subjects']:
            subject_name = subject_info['name']
            subject_display = subject_info['display_name']
            start_q = subject_info['start']
            end_q = subject_info['end']
            
            subject_correct = 0
            subject_total = end_q - start_q + 1
            
            # Get correct answers for this subject
            correct_answers = key.get(subject_name, [])
            
            # Score each question in this subject
            for q_idx, question_num in enumerate(range(start_q, end_q + 1)):
                if question_num in detected_answers:
                    detected = detected_answers[question_num]
                    correct_answer = correct_answers[q_idx] if q_idx < len(correct_answers) else 'A'
                    
                    # Handle multi-answer questions (like "A,B,C,D")
                    if ',' in str(correct_answer):
                        correct_options = [opt.strip() for opt in str(correct_answer).split(',')]
                        is_correct = detected['marked'] in correct_options
                    else:
                        is_correct = detected['marked'] == str(correct_answer).strip()
                    
                    if is_correct and not detected['is_multi_mark'] and not detected['is_blank']:
                        subject_correct += 1
                        total_correct += 1
                    
                    if detected['is_multi_mark']:
                        multi_marks += 1
                    if detected['is_blank']:
                        blank_answers += 1
                    
                    detailed_answers.append({
                        'question': question_num,
                        'subject': subject_name,
                        'subject_display': subject_display,
                        'marked': detected['marked'],
                        'correct': str(correct_answer).strip(),
                        'is_correct': is_correct,
                        'is_multi_mark': detected['is_multi_mark'],
                        'is_blank': detected['is_blank'],
                        'confidence': detected['confidence']
                    })
            
            subject_scores[subject_name] = {
                'score': subject_correct,
                'total': subject_total,
                'percentage': round((subject_correct / subject_total) * 100, 2),
                'display_name': subject_display
            }
        
        # Calculate overall statistics
        total_questions = layout['questions_total']
        accuracy_percentage = round((total_correct / total_questions) * 100, 2)
        
        return {
            'answers': detailed_answers,
            'subject_scores': subject_scores,
            'total_score': total_correct,
            'total_questions': total_questions,
            'accuracy_percentage': accuracy_percentage,
            'multi_marks': multi_marks,
            'blank_answers': blank_answers,
            'set_id': set_id,
            'summary': {
                'excellent': accuracy_percentage >= 80,
                'good': 60 <= accuracy_percentage < 80,
                'needs_improvement': accuracy_percentage < 60
            }
        }

    def _create_debug_overlay(self, warped_img: np.ndarray, detected_answers: Dict[int, Dict[str, Any]], 
                             results: Dict[str, Any], output_path: str):
        """Create debug overlay showing detection results"""
        debug_img = warped_img.copy()
        grid_config = self.config['bubble_grid']
        
        # Draw detected answers
        question_num = 1
        options = ['A', 'B', 'C', 'D']
        
        for col_idx, x_offset in enumerate(grid_config['column_x_offsets']):
            for row_idx in range(20):  # 20 questions per subject
                if question_num in detected_answers:
                    detected = detected_answers[question_num]
                    y_pos = grid_config['row_y_start'] + (row_idx * grid_config['row_y_step'])
                    
                    # Draw bubble circles and marks
                    for opt_idx, option in enumerate(options):
                        bubble_x = x_offset + (opt_idx * grid_config['option_x_step'])
                        bubble_y = y_pos
                        
                        # Circle color based on detection
                        if detected['marked'] == option:
                            color = (0, 255, 0) if not detected['is_multi_mark'] else (0, 0, 255)
                            thickness = 2
                        else:
                            color = (128, 128, 128)
                            thickness = 1
                            
                        cv2.circle(debug_img, (bubble_x, bubble_y), 
                                 grid_config['bubble_radius'], color, thickness)
                        
                        # Add option labels
                        cv2.putText(debug_img, option, (bubble_x - 5, bubble_y - 15),
                                  cv2.FONT_HERSHEY_SIMPLEX, 0.4, color, 1)
                    
                    # Add question number
                    cv2.putText(debug_img, str(question_num), 
                              (x_offset - 30, y_pos + 5),
                              cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
                
                question_num += 1
        
        # Add summary text
        summary_text = [
            f"Total Score: {results['total_score']}/{results['total_questions']}",
            f"Accuracy: {results['accuracy_percentage']}%",
            f"Multi-marks: {results['multi_marks']}",
            f"Blanks: {results['blank_answers']}"
        ]
        
        for i, text in enumerate(summary_text):
            cv2.putText(debug_img, text, (10, 30 + i * 25),
                      cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
        
        cv2.imwrite(output_path, debug_img)

    def export_results_to_excel(self, results_list: List[Dict[str, Any]], output_path: str):
        """Export results to Excel with multiple sheets"""
        with pd.ExcelWriter(output_path, engine='openpyxl') as writer:
            # Summary sheet
            summary_data = []
            for result in results_list:
                if 'error' not in result:
                    summary_data.append({
                        'Student_ID': result.get('student_id', 'N/A'),
                        'Set_ID': result['set_id'],
                        'Total_Score': result['total_score'],
                        'Total_Questions': result['total_questions'],
                        'Accuracy_Percentage': result['accuracy_percentage'],
                        'Multi_Marks': result['multi_marks'],
                        'Blank_Answers': result['blank_answers']
                    })
            
            summary_df = pd.DataFrame(summary_data)
            summary_df.to_excel(writer, sheet_name='Summary', index=False)
            
            # Subject-wise scores
            if results_list and 'subject_scores' in results_list[0]:
                subject_data = []
                for result in results_list:
                    if 'error' not in result:
                        for subject, scores in result['subject_scores'].items():
                            subject_data.append({
                                'Student_ID': result.get('student_id', 'N/A'),
                                'Set_ID': result['set_id'],
                                'Subject': scores['display_name'],
                                'Score': scores['score'],
                                'Total': scores['total'],
                                'Percentage': scores['percentage']
                            })
                
                subject_df = pd.DataFrame(subject_data)
                subject_df.to_excel(writer, sheet_name='Subject_Scores', index=False)
            
            # Detailed answers sheet
            detailed_data = []
            for result in results_list:
                if 'error' not in result and 'answers' in result:
                    for answer in result['answers']:
                        detailed_data.append({
                            'Student_ID': result.get('student_id', 'N/A'),
                            'Set_ID': result['set_id'],
                            'Question': answer['question'],
                            'Subject': answer['subject_display'],
                            'Marked_Answer': answer['marked'],
                            'Correct_Answer': answer['correct'],
                            'Is_Correct': answer['is_correct'],
                            'Is_Multi_Mark': answer['is_multi_mark'],
                            'Is_Blank': answer['is_blank'],
                            'Confidence': answer['confidence']
                        })
            
            if detailed_data:
                detailed_df = pd.DataFrame(detailed_data)
                detailed_df.to_excel(writer, sheet_name='Detailed_Answers', index=False)

# Example usage and testing
if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='Enhanced OMR Sheet Processor')
    parser.add_argument('--image', required=True, help='Path to OMR image')
    parser.add_argument('--key', required=True, help='Path to answer key (JSON/Excel)')
    parser.add_argument('--config', required=True, help='Path to config JSON')
    parser.add_argument('--set', required=False, help='Set ID (A/B/C/D)', default='A')
    parser.add_argument('--debug', required=False, help='Debug output image path')
    args = parser.parse_args()
    
    # Initialize processor
    omr = EnhancedOMRProcessor(args.key, args.config)
    
    # Process sheet
    result = omr.score_sheet_enhanced(args.image, args.set, debug_out=args.debug)
    
    # Print results
    if 'error' in result:
        print(f"Error: {result['error']}")
    else:
        print(f"Total Score: {result['total_score']}/{result['total_questions']}")
        print(f"Accuracy: {result['accuracy_percentage']}%")
        print("\nSubject-wise Scores:")
        for subject, scores in result['subject_scores'].items():
            print(f"  {scores['display_name']}: {scores['score']}/{scores['total']} ({scores['percentage']}%)")
        print(f"\nMulti-marks: {result['multi_marks']}")
        print(f"Blanks: {result['blank_answers']}")
        print(f"Processing time: {result['processing_time']:.2f}s")