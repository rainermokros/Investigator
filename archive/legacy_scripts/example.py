import pandas as pd
import numpy as np
from feature_analyzer import AutomatedFeatureAnalyzer
import matplotlib.pyplot as plt
import os

def create_sample_data():
    """
    Creates a sample DataFrame for demonstration.
    """
    np.random.seed(42)
    data = {
        'income': np.random.randint(20000, 150000, 1000),
        'age': np.random.randint(18, 70, 1000),
        'education': np.random.choice(['HighSchool', 'Bachelor', 'Master', 'PhD', 'SomeCollege'], 1000),
        'employment_status': np.random.choice(['Employed', 'Unemployed', 'Self-employed', 'Student'], 1000),
        'credit_score': np.random.randint(300, 850, 1000),
        'target': np.random.choice([0, 1], 1000, p=[0.7, 0.3])
    }
    return pd.DataFrame(data)


if __name__ == '__main__':
    # 1. Create sample data
    df = create_sample_data()
    X = df.drop('target', axis=1)
    y = df['target']
    target_rate = y.mean()

    # 2. Define manual overrides for segmentation
    manual_overrides = {
        'age': {
            'bad': (18, 36),
            'good': (36, 44),
            'default': 'neutral'
        },
        'credit_score': {
            'neutral': (513, 849),
            'good': (436, 513),
            'neutral2': (300, 436),
        },
        'education': {
            'neutral': ['PhD', 'HighSchool'],
            'good': ['Bachelor', 'Master'],
            'default': 'bad'
        },
        'employment_status': {
            'neutral': ['Unemployed', 'Self-employed'],
            'bad': ['Student'],
            'good': ['Employed']
        },
        'income': {
            'neutral': (20206, 131023),
            'good': (131023, 149981),
            'default': 'bad'
        }
    }


    # 3. Initialize and run the analyzer
    analyzer = AutomatedFeatureAnalyzer()
    analysis_results = analyzer.analyze_features(X, y, manual_overrides=manual_overrides)

    # 4. Generate and print the feature ranking report
    report = analyzer.generate_report(analysis_results)
    print("--- Feature Ranking Report ---")
    print(report)
    print("\n" + "="*50 + "\n")

    # 5. Generate and save plots for each feature
    print("--- Generating Feature Analysis Plots ---")
    for result in analysis_results:
        analyzer.plot_feature_summary(result, target_rate)
        analyzer.plot_feature_detail(result, target_rate)
