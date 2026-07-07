import pandas as pd
import joblib
import os

class MLPredictionEngine:
    def __init__(self, model_path=None):
        self.model = None
        self.label_encoders = None
        self.feature_names = None

        # Resolve default model path relative to project root (one level up from app/)
        if model_path is None:
            base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
            model_path = os.path.join(base_dir, 'models', 'time_predictor_model.joblib')

        self.model_path = model_path
        self.load_model()
    
    def load_model(self):
        """Load the trained ML model"""
        if not os.path.exists(self.model_path):
            raise FileNotFoundError(f"ML model file {self.model_path} not found. Please run train_model.py first.")
        
        model_data = joblib.load(self.model_path)
        self.model = model_data['model']
        self.label_encoders = model_data['label_encoders']
        self.feature_names = model_data['feature_names']
        print("✅ ML Model loaded successfully!")
    
    def prepare_input_features(self, form_data):
        """Convert form data to ML features"""
        # Map dropdown values to ML features
        complexity_map = {
            'Beginner': 1, 'Intermediate': 2, 'Advanced': 3, 'Expert': 4
        }
        
        size_map = {
            '1-2 questions': 1, '3-4 questions': 2, '5-6 questions': 3,
            '7-10 questions': 4, '10+ questions': 5,
            'Short (2-4 pages)': 1, 'Medium (5-8 pages)': 2, 
            'Long (9-12 pages)': 3, 'Thesis (13+ pages)': 4,
            'Short (5-10 slides)': 1, 'Medium (11-20 slides)': 2,
            'Long (21-30 slides)': 3, 'Extensive (30+ slides)': 4
        }
        
        team_map = {
            'Individual': 1, 'Pair (2 people)': 2, 
            'Small Team (3-4)': 3, 'Large Team (5+)': 4
        }
        
        due_date_map = {
            'Today/Tomorrow': 1, '2-3 days': 2, '4-7 days': 5,
            '1-2 weeks': 10, '2+ weeks': 21
        }
        
        # Convert form data to ML features
        ml_features = {
            'task_type': form_data['task_type'].lower().replace(' ', '_'),
            'subject': form_data['subject'].lower().replace(' ', '_'),
            'complexity': complexity_map[form_data['complexity']],
            'size_metric': size_map[form_data['size_metric']],
            'team_size': team_map[form_data['team_size']],
            'days_until_due': due_date_map[form_data['due_date']]
        }
        
        return ml_features
    
    def predict_time(self, form_data):
        """Predict time for a new task using trained ML model"""
        try:
            # Convert form data to ML features
            ml_features = self.prepare_input_features(form_data)
            
            # Convert to DataFrame
            input_df = pd.DataFrame([ml_features])
            
            # Encode categorical features using trained label encoders
            input_encoded = input_df.copy()
            for col in ['task_type', 'subject']:
                if col in self.label_encoders:
                    # Handle unseen categories
                    try:
                        input_encoded[col] = self.label_encoders[col].transform(input_df[col])
                    except ValueError:
                        # If category not seen during training, use most common
                        input_encoded[col] = 0
            
            # Ensure correct feature order
            input_encoded = input_encoded[self.feature_names]
            
            # Make prediction using trained Random Forest
            predicted_hours = self.model.predict(input_encoded)[0]
            predicted_hours = max(0.5, round(predicted_hours, 1))
            
            # Generate breakdown
            breakdown = self.generate_breakdown(ml_features['task_type'], predicted_hours)
            
            return {
                'success': True,
                'estimated_hours': predicted_hours,
                'breakdown': breakdown,
                'confidence': self.get_confidence_level(predicted_hours),
                'method': 'ml'
            }
            
        except Exception as e:
            return {
                'success': False,
                'error': str(e),
                'estimated_hours': None
            }
    
    def generate_breakdown(self, task_type, total_hours):
        """Generate time breakdown based on task type"""
        if task_type == 'programming':
            return {
                'research_planning': round(total_hours * 0.2, 1),
                'coding_implementation': round(total_hours * 0.5, 1),
                'testing_debugging': round(total_hours * 0.2, 1),
                'documentation': round(total_hours * 0.1, 1)
            }
        elif task_type == 'research':
            return {
                'literature_review': round(total_hours * 0.3, 1),
                'analysis_research': round(total_hours * 0.4, 1),
                'writing': round(total_hours * 0.2, 1),
                'editing_formatting': round(total_hours * 0.1, 1)
            }
        elif task_type == 'presentation':
            return {
                'content_research': round(total_hours * 0.3, 1),
                'slide_creation': round(total_hours * 0.4, 1),
                'rehearsal_practice': round(total_hours * 0.2, 1),
                'team_coordination': round(total_hours * 0.1, 1)
            }
        else:
            return {
                'planning': round(total_hours * 0.3, 1),
                'execution': round(total_hours * 0.5, 1),
                'review': round(total_hours * 0.2, 1)
            }
    
    def get_confidence_level(self, hours):
        """Determine confidence level based on prediction"""
        if hours < 5:
            return 'high'
        elif hours < 15:
            return 'medium'
        else:
            return 'low'

# Global ML prediction engine instance
ml_prediction_engine = MLPredictionEngine()

def get_prediction(form_data):
    """Global function to get ML time prediction"""
    return ml_prediction_engine.predict_time(form_data)