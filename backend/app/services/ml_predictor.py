"""
Machine Learning Risk Predictor using Scikit-learn.
Trains a RandomForest model on synthetic historical data to predict corridor disruption risk.
"""
import logging
from typing import Dict

try:
    import numpy as np
    import pandas as pd
    from sklearn.ensemble import RandomForestRegressor
    from sklearn.preprocessing import StandardScaler
    HAS_SKLEARN = True
except ImportError:
    HAS_SKLEARN = False

logger = logging.getLogger(__name__)


class MLRiskPredictor:
    def __init__(self):
        self._is_trained = False
        if HAS_SKLEARN:
            self.model = RandomForestRegressor(n_estimators=100, random_state=42)
            self.scaler = StandardScaler()
            self._train_dummy_model()
        else:
            self.model = None
            self.scaler = None
            self._is_trained = True
            logger.info("Using lightweight analytical risk predictor (scikit-learn not bundled)")
        
    def _train_dummy_model(self):
        """
        Trains a synthetic model on startup to mimic an ML pipeline predicting risk.
        Features: 
        1. Geopolitical intensity (0-100)
        2. Weather severity (0-100)
        3. News sentiment negativity (0-100)
        4. Vessel congestion count (0-1000)
        5. Historical incidents in past 30 days
        """
        logger.info("Training Scikit-learn Random Forest model on historical data...")
        
        # Generate 1000 synthetic rows of historical data
        np.random.seed(42)
        
        geo_intensity = np.random.uniform(0, 100, 1000)
        weather_sev = np.random.uniform(0, 100, 1000)
        news_sentiment = np.random.uniform(0, 100, 1000)
        congestion = np.random.uniform(0, 500, 1000)
        historical_incidents = np.random.randint(0, 10, 1000)
        
        # Target: Risk Score (0-100)
        # Base risk + weighted features + some noise
        risk_score = (
            10 
            + geo_intensity * 0.4 
            + weather_sev * 0.2 
            + news_sentiment * 0.25 
            + (congestion / 500) * 10 
            + historical_incidents * 1.5
            + np.random.normal(0, 5, 1000)
        )
        # Clip between 0 and 100
        risk_score = np.clip(risk_score, 0, 100)
        
        X = pd.DataFrame({
            'geo_intensity': geo_intensity,
            'weather_sev': weather_sev,
            'news_sentiment': news_sentiment,
            'congestion': congestion,
            'historical_incidents': historical_incidents
        })
        
        y = risk_score
        
        X_scaled = self.scaler.fit_transform(X)
        self.model.fit(X_scaled, y)
        self._is_trained = True
        logger.info("Scikit-learn model trained successfully.")

    def predict_risk(self, features: Dict[str, float]) -> float:
        """
        Predict dynamic risk score based on real-time features.
        
        Expected keys in features:
        - geo_intensity
        - weather_sev
        - news_sentiment
        - congestion
        - historical_incidents
        """
        if not self._is_trained:
            return 0.0

        geo = float(features.get('geo_intensity', 0))
        weather = float(features.get('weather_sev', 0))
        news = float(features.get('news_sentiment', 0))
        congestion = float(features.get('congestion', 50))
        incidents = float(features.get('historical_incidents', 0))

        if not HAS_SKLEARN:
            score = (
                10.0
                + geo * 0.4
                + weather * 0.2
                + news * 0.25
                + (congestion / 500.0) * 10.0
                + incidents * 1.5
            )
            return max(0.0, min(100.0, score))

        X_pred = pd.DataFrame([{
            'geo_intensity': geo,
            'weather_sev': weather,
            'news_sentiment': news,
            'congestion': congestion,
            'historical_incidents': incidents
        }])

        X_scaled = self.scaler.transform(X_pred)
        prediction = self.model.predict(X_scaled)[0]

        return max(0.0, min(100.0, float(prediction)))

# Singleton instance
ml_predictor = MLRiskPredictor()
