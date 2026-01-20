#!/usr/bin/env python3
"""
XGBoost 3-Class Wheel Strategy Classifier - Training Script

This script:
1. Loads wheel target data (1,149 weeks × 13,896 features)
2. Trains XGBoost classifier on all features
3. Selects top 300 most important features
4. Retrains on top 300 features
5. Evaluates performance with cross-validation
6. Saves final model and feature list

Output:
  - wheel_classifier_v2.pkl (final model)
  - top_300_features.txt (feature names)
  - training_report_v2.txt (performance metrics)

Usage:
  python3 train_xgboost_classifier.py
"""

import pandas as pd
import numpy as np
import xgboost as xgb
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
from sklearn.metrics import classification_report, confusion_matrix, accuracy_score
from sklearn.preprocessing import LabelEncoder
import matplotlib.pyplot as plt
import seaborn as sns
from datetime import datetime
import joblib
import warnings
warnings.filterwarnings('ignore')


def train_xgboost_wheel_classifier(
    features_path='features_with_wheel_targets.parquet',
    n_features=50,  # Reduced from 300 to prevent overfitting
    test_size=0.2,
    random_state=42,
    n_estimators=200,
    max_depth=3,  # Reduced from 6 to prevent overfitting
    learning_rate=0.05,  # Reduced from 0.1 for better generalization
    min_child_weight=3,  # Added regularization
    subsample=0.8,  # Add row sampling
    colsample_bytree=0.8  # Add feature sampling
):
    """
    Train XGBoost 3-class classifier for wheel strategy.

    Args:
        features_path: Path to features with wheel targets
        n_features: Number of top features to select
        test_size: Train/test split ratio
        random_state: Random seed
        n_estimators: XGBoost n_estimators
        max_depth: XGBoost max_depth
        learning_rate: XGBoost learning rate

    Returns:
        Trained model and metadata
    """

    print("="*70)
    print("XGBOOST 3-CLASS WHEEL STRATEGY CLASSIFIER - V2")
    print("="*70)

    # 1. Load data
    print(f"\n1. Loading data from {features_path}...")

    df = pd.read_parquet(features_path)

    print(f"   ✓ Loaded shape: {df.shape}")
    print(f"   Features: {df.shape[1] - 1}")
    print(f"   Samples: {df.shape[0]}")

    # 2. Prepare features and target
    print(f"\n2. Preparing features and target...")

    target_col = 'wheel_target'
    feature_cols = [col for col in df.columns if col != target_col]

    X = df[feature_cols].copy()
    y = df[target_col].copy()

    # Encode labels (-1, 0, 1) → (0, 1, 2) for XGBoost
    label_encoder = LabelEncoder()
    y_encoded = label_encoder.fit_transform(y)

    print(f"   ✓ Features: {X.shape}")
    print(f"   ✓ Target: {y.shape}")

    # Show class distribution
    class_counts = y.value_counts().sort_index()
    total = len(y)

    print(f"\n   Class Distribution:")
    for class_id, count in class_counts.items():
        if class_id == -1:
            label = "UP (PUT)"
        elif class_id == 0:
            label = "SIDEWAYS (IC)"
        else:
            label = "DOWN (CALL)"
        print(f"     {label:20} {count:4} ({count/total*100:5.1f}%)")

    # 3. Split data (TIME SERIES SPLIT - not random!)
    print(f"\n3. Splitting data (Time-Series split)...")

    # Sort by date to ensure temporal order
    df_sorted = df.sort_index()
    X_sorted = df_sorted[feature_cols]
    y_sorted = df_sorted[target_col]

    # Split: First 80% for training, last 20% for testing
    split_idx = int(len(X_sorted) * (1 - test_size))

    X_train = X_sorted.iloc[:split_idx]
    X_test = X_sorted.iloc[split_idx:]
    y_train = y_sorted.iloc[:split_idx]
    y_test = y_sorted.iloc[split_idx:]

    # Encode labels
    label_encoder = LabelEncoder()
    y_train_encoded = label_encoder.fit_transform(y_train)
    y_test_encoded = label_encoder.transform(y_test)

    print(f"   ✓ Train: {X_train.shape[0]} samples ({X_train.index[0]} to {X_train.index[-1]})")
    print(f"   ✓ Test:  {X_test.shape[0]} samples ({X_test.index[0]} to {X_test.index[-1]})")
    print(f"   ⚠ NOTE: Time-series split (train on past, test on future)")

    # 4. Train initial XGBoost on ALL features (for feature importance)
    print(f"\n4. Training initial XGBoost on ALL {X.shape[1]} features...")
    print(f"   Parameters:")
    print(f"     - n_estimators: {n_estimators}")
    print(f"     - max_depth: {max_depth}")
    print(f"     - learning_rate: {learning_rate}")
    print(f"     - min_child_weight: {min_child_weight}")
    print(f"     - subsample: {subsample}")
    print(f"     - colsample_bytree: {colsample_bytree}")
    print(f"     - objective: multi:softprob")
    print(f"     - num_class: 3")

    model_all = xgb.XGBClassifier(
        n_estimators=n_estimators,
        max_depth=max_depth,
        learning_rate=learning_rate,
        min_child_weight=min_child_weight,
        subsample=subsample,
        colsample_bytree=colsample_bytree,
        objective='multi:softprob',
        num_class=3,
        eval_metric='mlogloss',
        random_state=random_state,
        n_jobs=-1,
        tree_method='hist'  # Faster for large datasets
    )

    print(f"   Training...")
    model_all.fit(X_train, y_train_encoded)

    # 5. Get feature importance
    print(f"\n5. Calculating feature importance...")

    importance = model_all.feature_importances_

    # Create dataframe of feature importance
    feature_importance_df = pd.DataFrame({
        'feature': feature_cols,
        'importance': importance
    }).sort_values('importance', ascending=False)

    print(f"   ✓ Total features: {len(feature_importance_df)}")

    # 6. Select top N features
    print(f"\n6. Selecting top {n_features} features...")

    top_features = feature_importance_df.head(n_features)
    top_feature_names = top_features['feature'].tolist()

    print(f"   ✓ Selected top {n_features} features")
    print(f"   Cumulative importance: {top_features['importance'].sum():.4f}")

    # Show top 20 features
    print(f"\n   Top 20 Most Important Features:")
    print(f"   {'Rank':<6} {'Feature':<50} {'Importance':<12}")
    print(f"   {'-'*70}")
    for i, row in top_features.head(20).iterrows():
        print(f"   {i+1:<6} {row['feature']:<50} {row['importance']:.6f}")

    # Save top features list
    top_features_path = f'top_{n_features}_features.txt'
    with open(top_features_path, 'w') as f:
        for feat in top_feature_names:
            f.write(f"{feat}\n")

    print(f"\n   ✓ Saved feature list to {top_features_path}")

    # 7. Prepare data with top features only
    print(f"\n7. Preparing data with top {n_features} features...")

    X_train_top = X_train[top_feature_names]
    X_test_top = X_test[top_feature_names]

    print(f"   ✓ Train shape: {X_train_top.shape}")
    print(f"   ✓ Test shape: {X_test_top.shape}")

    # 8. Train final model on top features
    print(f"\n8. Training final XGBoost on top {n_features} features...")

    model_final = xgb.XGBClassifier(
        n_estimators=n_estimators,
        max_depth=max_depth,
        learning_rate=learning_rate,
        min_child_weight=min_child_weight,
        subsample=subsample,
        colsample_bytree=colsample_bytree,
        objective='multi:softprob',
        num_class=3,
        eval_metric='mlogloss',
        random_state=random_state,
        n_jobs=-1,
        tree_method='hist'
    )

    print(f"   Training...")

    model_final.fit(
        X_train_top, y_train_encoded,
        eval_set=[(X_test_top, y_test_encoded)],
        verbose=False
    )

    print(f"   ✓ Training complete")

    # 9. Evaluate model
    print(f"\n9. Evaluating model...")

    # Predictions
    y_pred = model_final.predict(X_test_top)
    y_pred_proba = model_final.predict_proba(X_test_top)

    # Accuracy
    accuracy = accuracy_score(y_test_encoded, y_pred)
    print(f"   ✓ Overall Accuracy: {accuracy*100:.1f}%")

    # Classification report
    print(f"\n   Classification Report:")
    target_names = ['UP (PUT)', 'SIDEWAYS (IC)', 'DOWN (CALL)']
    report = classification_report(y_test_encoded, y_pred, target_names=target_names)
    print(f"   {report}")

    # Confusion matrix
    cm = confusion_matrix(y_test_encoded, y_pred)

    print(f"\n   Confusion Matrix:")
    print(f"   {'':15} {'Pred UP':>10} {'Pred SW':>10} {'Pred DN':>10}")
    print(f"   {'-'*50}")
    for i, true_label in enumerate(target_names):
        print(f"   {true_label:<15} {cm[i, 0]:>10} {cm[i, 1]:>10} {cm[i, 2]:>10}")

    # Per-class accuracy
    print(f"\n   Per-Class Accuracy:")
    for i, true_label in enumerate(target_names):
        class_acc = cm[i, i] / cm[i, :].sum() if cm[i, :].sum() > 0 else 0
        print(f"     {true_label:15} {class_acc*100:5.1f}%")

    # 10. Cross-validation
    print(f"\n10. Performing 5-fold stratified cross-validation...")

    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=random_state)

    cv_scores = cross_val_score(
        model_final,
        X_train_top,
        y_train_encoded,
        cv=cv,
        scoring='accuracy',
        n_jobs=-1
    )

    print(f"   ✓ CV Accuracy: {cv_scores.mean()*100:.1f}% (+/- {cv_scores.std()*100:.1f}%)")
    cv_scores_str = [f"{s*100:.1f}%" for s in cv_scores]
    print(f"   ✓ CV Scores: {cv_scores_str}")

    # 11. Feature importance analysis for top features
    print(f"\n11. Feature importance analysis...")

    # Get importance for final model
    importance_final = model_final.feature_importances_

    top_features_importance = pd.DataFrame({
        'feature': top_feature_names,
        'importance': importance_final
    }).sort_values('importance', ascending=False)

    # Plot top 30 features
    fig, axes = plt.subplots(1, 2, figsize=(16, 6))

    # Top 30 features bar chart
    axes[0].barh(range(30), top_features_importance['importance'].head(30).values[::-1])
    axes[0].set_yticks(range(30))
    axes[0].set_yticklabels(top_features_importance['feature'].head(30).values[::-1])
    axes[0].set_xlabel('Importance')
    axes[0].set_title('Top 30 Feature Importance')
    axes[0].invert_yaxis()

    # Feature importance distribution
    axes[1].hist(top_features_importance['importance'], bins=50, alpha=0.7, edgecolor='black')
    axes[1].set_xlabel('Importance')
    axes[1].set_ylabel('Frequency')
    axes[1].set_title('Feature Importance Distribution')
    axes[1].axvline(top_features_importance['importance'].mean(),
                   color='red', linestyle='--', label='Mean')
    axes[1].legend()

    plt.tight_layout()

    plot_path = 'xgboost_training_analysis_v2.png'
    plt.savefig(plot_path, dpi=150, bbox_inches='tight')
    print(f"   ✓ Saved visualization to {plot_path}")

    # 12. Save model
    print(f"\n12. Saving model...")

    model_data = {
        'model': model_final,
        'feature_names': top_feature_names,
        'label_encoder': label_encoder,
        'label_classes': label_encoder.classes_.tolist(),  # Encoded classes
        'label_names': ['UP (PUT)', 'SIDEWAYS (IC)', 'DOWN (CALL)'],  # Human-readable
        'label_mapping': {0: -1, 1: 0, 2: 1},  # Encoded → Original
        'training_shape': X_train_top.shape,
        'n_features': n_features,
        'parameters': {
            'n_estimators': n_estimators,
            'max_depth': max_depth,
            'learning_rate': learning_rate,
            'min_child_weight': min_child_weight,
            'subsample': subsample,
            'colsample_bytree': colsample_bytree,
            'random_state': random_state
        },
        'performance': {
            'accuracy': float(accuracy),
            'cv_accuracy_mean': float(cv_scores.mean()),
            'cv_accuracy_std': float(cv_scores.std()),
            'confusion_matrix': cm.tolist(),
            'classification_report': report
        },
        'feature_importance': top_features_importance.to_dict('records')
    }

    model_path = 'wheel_classifier_v2.pkl'
    joblib.dump(model_data, model_path)

    print(f"   ✓ Saved model to {model_path}")

    # 13. Save training report
    print(f"\n13. Saving training report...")

    report_path = 'training_report_v2.txt'
    with open(report_path, 'w') as f:
        f.write("XGBOOST 3-CLASS WHEEL STRATEGY CLASSIFIER - V2\n")
        f.write("="*70 + "\n\n")
        f.write(f"Training Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"Data Shape: {df.shape}\n")
        f.write(f"Features Selected: {n_features} (from {X.shape[1]})\n")
        f.write(f"Train Samples: {X_train_top.shape[0]}\n")
        f.write(f"Test Samples: {X_test_top.shape[0]}\n\n")

        f.write("Model Parameters:\n")
        f.write(f"  n_estimators: {n_estimators}\n")
        f.write(f"  max_depth: {max_depth}\n")
        f.write(f"  learning_rate: {learning_rate}\n")
        f.write(f"  min_child_weight: {min_child_weight}\n")
        f.write(f"  subsample: {subsample}\n")
        f.write(f"  colsample_bytree: {colsample_bytree}\n")
        f.write(f"  objective: multi:softprob\n")
        f.write(f"  num_class: 3\n")
        f.write(f"  split_type: Time-Series (train on past, test on future)\n\n")

        f.write("Performance:\n")
        f.write(f"  Test Accuracy: {accuracy*100:.2f}%\n")
        f.write(f"  CV Accuracy:   {cv_scores.mean()*100:.2f}% (+/- {cv_scores.std()*100:.2f}%)\n\n")

        f.write("Classification Report:\n")
        f.write(f"{report}\n")

        f.write("\nConfusion Matrix:\n")
        f.write(f"{'':15} {'Pred UP':>10} {'Pred SW':>10} {'Pred DN':>10}\n")
        f.write(f"{'-'*50}\n")
        for i, true_label in enumerate(target_names):
            f.write(f"{true_label:<15} {cm[i, 0]:>10} {cm[i, 1]:>10} {cm[i, 2]:>10}\n")

        f.write("\nTop 30 Features:\n")
        for i, row in top_features_importance.head(30).iterrows():
            f.write(f"  {i+1:3}. {row['feature']:<50} {row['importance']:.6f}\n")

        f.write(f"\nFiles Created:\n")
        f.write(f"  1. {model_path} - Trained model\n")
        f.write(f"  2. {top_features_path} - Top features list\n")
        f.write(f"  3. {plot_path} - Visualization\n")
        f.write(f"  4. {report_path} - This report\n")

    print(f"   ✓ Saved report to {report_path}")

    # 14. Summary
    print(f"\n" + "="*70)
    print("SUMMARY")
    print("="*70)
    print(f"\n✓ Model trained successfully!")
    print(f"\nModel Performance:")
    print(f"  Test Accuracy:  {accuracy*100:.1f}%")
    print(f"  CV Accuracy:    {cv_scores.mean()*100:.1f}% +/- {cv_scores.std()*100:.1f}%")
    print(f"\nFeatures: {n_features} selected from {X.shape[1]}")
    print(f"  Cumulative importance: {top_features['importance'].sum():.4f}")

    print(f"\nFiles Created:")
    print(f"  1. {model_path}")
    print(f"  2. {top_features_path}")
    print(f"  3. {plot_path}")
    print(f"  4. {report_path}")

    print(f"\nNext Steps:")
    print(f"  1. Review feature importance in {plot_path}")
    print(f"  2. Test model: python3 predict_with_classifier_v2.py")
    print(f"  3. Deploy: python3 monday_startup_v2.py")

    return model_data


if __name__ == '__main__':
    import sys

    features_path = sys.argv[1] if len(sys.argv) > 1 else 'features_with_wheel_targets.parquet'

    result = train_xgboost_wheel_classifier(
        features_path=features_path,
        n_features=50,  # Reduced from 300
        n_estimators=200,
        max_depth=3,  # Reduced from 6
        learning_rate=0.05,  # Reduced from 0.1
        min_child_weight=3,  # Added
        subsample=0.8,  # Added
        colsample_bytree=0.8  # Added
    )

    if result:
        print("\n" + "="*70)
        print("✓ XGBOOST TRAINING COMPLETE!")
        print("="*70)
    else:
        print("\n✗ Training failed!")
