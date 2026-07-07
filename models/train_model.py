import pandas as pd
import numpy as np
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import train_test_split
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.preprocessing import LabelEncoder
import joblib
import os

class MLTimePredictor:
    def __init__(self):
        self.model = None
        self.label_encoders = {}
        self.feature_names = []
        
    def prepare_features(self, df):
        """Convert categorical features to numerical for ML"""
        df_encoded = df.copy()
        
        # Encode categorical columns
        categorical_columns = ['task_type', 'subject']
        for col in categorical_columns:
            if col not in self.label_encoders:
                self.label_encoders[col] = LabelEncoder()
                df_encoded[col] = self.label_encoders[col].fit_transform(df[col])
            else:
                df_encoded[col] = self.label_encoders[col].transform(df[col])
        
        # Define feature columns for ML model
        self.feature_names = ['task_type', 'subject', 'complexity', 'size_metric', 'team_size', 'days_until_due']
        
        return df_encoded[self.feature_names]
    
    def train(self, data_path='data/training_data.csv'):
        """Train the Random Forest ML model on YOUR dataset"""
        # Load YOUR data - no synthetic generation
        if not os.path.exists(data_path):
            raise FileNotFoundError(f"""
❌ Training data file {data_path} not found!

Please:
1. Create data/training_data.csv
2. Add your 100 samples with columns:
   task_type,subject,complexity,size_metric,team_size,days_until_due,actual_hours
3. Run this script again

Example format:
programming,machine_learning,3,2,1,7,14.5
research,data_science,4,3,1,14,28.0
""")
            
        df = pd.read_csv(data_path)
        print(f"✅ Loaded YOUR dataset with {len(df)} rows")
        
        # Check for required columns
        required_columns = ['task_type', 'subject', 'complexity', 'size_metric', 'team_size', 'days_until_due', 'actual_hours']
        missing_columns = [col for col in required_columns if col not in df.columns]
        if missing_columns:
            raise ValueError(f"Missing columns in your dataset: {missing_columns}")
        
        # Check dataset size
        if len(df) < 10:
            raise ValueError("Need at least 10 samples to train model")
        elif len(df) < 50:
            print("⚠️  Warning: Small dataset. Consider adding more samples for better accuracy.")
        
        # Prepare features for ML
        X = self.prepare_features(df)
        y = df['actual_hours']
        
        # Split data for training and testing
        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=0.2, random_state=42
        )
        
        print(f"📊 Training set: {len(X_train)} rows")
        print(f"📊 Testing set: {len(X_test)} rows")
        
        # Train Random Forest model on YOUR data
        self.model = RandomForestRegressor(
            n_estimators=100,
            max_depth=15,
            min_samples_split=5,
            min_samples_leaf=2,
            random_state=42
        )
        
        print("🔄 Training Random Forest model on YOUR data...")
        self.model.fit(X_train, y_train)
        
        # Evaluate model performance
        train_score = self.model.score(X_train, y_train)
        test_score = self.model.score(X_test, y_test)
        
        y_pred = self.model.predict(X_test)
        mae = mean_absolute_error(y_test, y_pred)
        
        print("\n📈 Model Performance (Trained on YOUR Data):")
        print(f"   Training R² Score: {train_score:.3f}")
        print(f"   Testing R² Score: {test_score:.3f}")
        print(f"   Mean Absolute Error: {mae:.2f} hours")
        
        # Feature importance
        feature_importance = pd.DataFrame({
            'feature': self.feature_names,
            'importance': self.model.feature_importances_
        }).sort_values('importance', ascending=False)
        
        print("\n🔍 Feature Importance (What Matters Most):")
        for _, row in feature_importance.iterrows():
            print(f"   {row['feature']}: {row['importance']:.3f}")
        
        return train_score, test_score, mae
    
    def predict(self, input_features):
        """Predict time for new task using trained ML model"""
        if self.model is None:
            raise ValueError("Model not trained yet! Run train() first.")
        
        # Convert input to DataFrame
        input_df = pd.DataFrame([input_features])
        
        # Encode categorical features using trained encoders
        input_encoded = self.prepare_features(input_df)
        
        # Make prediction using trained Random Forest
        prediction = self.model.predict(input_encoded)[0]
        
        return max(0.5, round(prediction, 1))
    
    def save_model(self, filepath='models/time_predictor_model.joblib'):
        """Save trained model and encoders"""
        if self.model is None:
            raise ValueError("No model to save! Train the model first.")
            
        # Create directory if it doesn't exist
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
            
        model_data = {
            'model': self.model,
            'label_encoders': self.label_encoders,
            'feature_names': self.feature_names
        }
        joblib.dump(model_data, filepath)
        print(f"💾 Model saved to {filepath}")
    
    def load_model(self, filepath='models/time_predictor_model.joblib'):
        """Load trained model and encoders"""
        if not os.path.exists(filepath):
            raise FileNotFoundError(f"Model file {filepath} not found!")
            
        model_data = joblib.load(filepath)
        self.model = model_data['model']
        self.label_encoders = model_data['label_encoders']
        self.feature_names = model_data['feature_names']
        print(f"🔧 Model loaded from {filepath}")

def main():
    """Main training function - trains on YOUR uploaded data"""
    try:
        # Initialize ML predictor
        predictor = MLTimePredictor()
        
        # Train model on YOUR data
        predictor.train('data/training_data.csv')
        
        # Save model for future use
        predictor.save_model('models/time_predictor_model.joblib')
        
        print("\n✅ ML Model successfully trained on YOUR dataset!")
        print("🎯 Now run: python app/app.py")
        
    except Exception as e:
        print(f"❌ Error: {e}")

if __name__ == "__main__":
    main()