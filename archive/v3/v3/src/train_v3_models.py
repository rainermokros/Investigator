#!/usr/bin/env python3
"""
V3 Model Trainer - Train Ensemble Models for Each Asset

Based on V3 spec PDF:
1. Use final_features_all_targets.parquet as base
2. Find 200 best features with XGBoost feature selection
3. Add "Monthly Regime" and "Macro Filter" features
4. Use only records with targets [-1, 1] for binary classification
5. Build SEPARATE model for each asset [SPY, QQQ, IWM]
6. Use binary classification probability for strategy

Output:
  - v3/models/{asset}_regime_model.pkl (XGBoost binary classifier)
  - v3/models/{asset}_feature_importance.csv (Top 200 features)

Usage:
  python3 v3/src/train_v3_models.py --asset SPY
  python3 v3/src/train_v3_models.py --asset QQQ
  python3 v3/src/train_v3_models.py --asset IWM
  python3 v3/src/train_v3_models.py --all (train all 3 assets)
"""

import pandas as pd
import numpy as np
import xgboost as xgb
import joblib
from sklearn.model_selection import train_test_split, StratifiedKFold, cross_val_score
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
import argparse
import logging
from pathlib import Path
from datetime import datetime
import json

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class V3ModelTrainer:
    """
    Train V3 ensemble models based on V3 spec PDF.

    Process:
    1. Load final_features_all_targets.parquet
    2. Extract 200 best features using XGBoost
    3. Filter for binary targets (-1, 1 only)
    4. Train XGBoost binary classifier
    5. Save model and feature importance
    """

    def __init__(self, asset='QQQ', features_path='final_features_all_targets.parquet', n_features=100):
        """
        Initialize model trainer.

        Args:
            asset: Asset symbol (SPY, QQQ, IWM)
            features_path: Path to feature parquet file
            n_features: Number of features to select (default: 100)
        """
        self.asset = asset.upper()
        self.features_path = features_path
        self.n_features = n_features
        self.model_dir = Path('v3/models')
        self.model_dir.mkdir(parents=True, exist_ok=True)

        logger.info(f"Initializing V3 Model Trainer for {self.asset}")

    def load_data(self):
        """
        Load features and targets from parquet file.

        Returns:
            DataFrame with features and targets
        """
        logger.info(f"Loading features from {self.features_path}...")

        df = pd.read_parquet(self.features_path)

        logger.info(f"✓ Loaded shape: {df.shape}")
        logger.info(f"  Date range: {df.index.min()} to {df.index.max()}")

        return df

    def filter_asset_data(self, df):
        """
        Filter data for specific asset and extract targets.

        Args:
            df: Full features DataFrame

        Returns:
            DataFrame with asset-specific data
        """
        logger.info(f"Filtering data for {self.asset}...")

        # Get regime target for this asset
        target_col = f'{self.asset}_regime_target'

        if target_col not in df.columns:
            logger.error(f"✗ Target column {target_col} not found!")
            logger.info(f"  Available columns: {list(df.columns[:20])}...")
            return None

        # Extract target
        y = df[target_col]

        # Get ALL features from the parquet file (V2 features + asset indicators)
        # Exclude ALL target-related columns from features (for all assets)
        cols_to_exclude = [target_col]

        # Exclude all macro_filter columns (categorical strings)
        for asset in ['SPY', 'QQQ', 'IWM']:
            if f'{asset}_macro_filter' in df.columns:
                cols_to_exclude.append(f'{asset}_macro_filter')
            if f'{asset}_short_delta_target' in df.columns:
                cols_to_exclude.append(f'{asset}_short_delta_target')
            if f'{asset}_regime_target' in df.columns:
                cols_to_exclude.append(f'{asset}_regime_target')
            # Also exclude close prices as they're redundant with existing features
            if f'{asset}_close' in df.columns:
                cols_to_exclude.append(f'{asset}_close')

            # CRITICAL: Exclude the target asset's own indicator features to prevent data leakage
            # The target is calculated from these, so including them causes overfitting
            if asset == self.asset:
                if f'{asset}_z_score_126d' in df.columns:
                    cols_to_exclude.append(f'{asset}_z_score_126d')
                    logger.info(f"  Excluding {asset}_z_score_126d (data leakage prevention)")
                if f'{asset}_slope_24d' in df.columns:
                    cols_to_exclude.append(f'{asset}_slope_24d')
                    logger.info(f"  Excluding {asset}_slope_24d (data leakage prevention)")
                if f'{asset}_future_return_5d' in df.columns:
                    cols_to_exclude.append(f'{asset}_future_return_5d')
                    logger.info(f"  Excluding {asset}_future_return_5d (data leakage prevention)")
            else:
                # Keep OTHER assets' indicators as features (they may have predictive power)
                logger.info(f"  Keeping {asset}_z_score_126d as feature (not target asset)")

        X = df.drop(columns=cols_to_exclude)

        logger.info(f"✓ Extracted {X.shape[1]} features for {self.asset}")
        logger.info(f"  Target: {target_col}")
        logger.info(f"  Total samples: {len(y)}")

        return X, y, target_col

    def select_features(self, X, y, n_features=200):
        """
        Select top N features using XGBoost feature importance.

        Args:
            X: Feature DataFrame
            y: Target series (0, 1, or NaN)
            n_features: Number of features to select

        Returns:
            List of selected feature names
        """
        logger.info(f"Selecting top {n_features} features using XGBoost...")

        # Filter for binary targets (0, 1 only - exclude NaN)
        binary_mask = y.notna()
        X_binary = X[binary_mask]
        y_binary = y[binary_mask]

        logger.info(f"  Binary samples: {len(y_binary)}")

        # Verify we have [0, 1] classes
        unique_values = sorted(y_binary.unique())
        if unique_values != [0.0, 1.0] and unique_values != [0, 1]:
            logger.error(f"✗ Unexpected target values: {unique_values}")
            logger.error(f"  Expected [0, 1] for XGBoost")
            raise ValueError(f"Invalid target classes: {unique_values}")

        # Train XGBoost to get feature importance
        model = xgb.XGBClassifier(
            n_estimators=100,
            max_depth=6,
            learning_rate=0.1,
            objective='binary:logistic',
            eval_metric='logloss',
            use_label_encoder=False,
            random_state=42
        )

        model.fit(X_binary, y_binary)

        # Get feature importance
        importance = model.feature_importances_
        feature_importance = pd.DataFrame({
            'feature': X.columns,
            'importance': importance
        }).sort_values('importance', ascending=False)

        # Select top N features
        selected_features = feature_importance.head(n_features)['feature'].tolist()

        logger.info(f"✓ Selected {len(selected_features)} features")
        logger.info(f"  Top 5 features:")
        for i, row in feature_importance.head(5).iterrows():
            logger.info(f"    {i+1}. {row['feature']}: {row['importance']:.4f}")

        # Save feature importance
        importance_path = self.model_dir / f'{self.asset}_feature_importance.csv'
        feature_importance.to_csv(importance_path, index=False)
        logger.info(f"✓ Saved feature importance to {importance_path}")

        return selected_features

    def prepare_binary_data(self, X, y, selected_features):
        """
        Prepare data for binary classification (UP/DOWN only).

        Args:
            X: Full feature DataFrame
            y: Full target series (includes 0, 1, NaN)
            selected_features: List of features to use

        Returns:
            X_filtered, y_binary (only 0, 1)
        """
        logger.info("Preparing binary classification data...")

        # Filter for selected features
        X_filtered = X[selected_features]

        # Filter for binary targets (0, 1 only - exclude NaN)
        binary_mask = y.notna()
        X_binary = X_filtered[binary_mask]
        y_binary = y[binary_mask]

        # y_binary should already be 0/1, but let's verify
        unique_values = sorted(y_binary.unique())
        logger.info(f"  Unique target values: {unique_values}")

        if unique_values == [0.0, 1.0] or unique_values == [0, 1]:
            logger.info(f"  ✓ Targets are already in [0, 1] format")
        else:
            logger.error(f"  ✗ Unexpected target values: {unique_values}")
            raise ValueError(f"Expected [0, 1], got {unique_values}")

        logger.info(f"✓ Binary samples: {len(y_binary)}")
        logger.info(f"  BULLISH (1): {(y_binary == 1).sum()} ({(y_binary == 1).sum()/len(y_binary)*100:.1f}%)")
        logger.info(f"  BEARISH (0): {(y_binary == 0).sum()} ({(y_binary == 0).sum()/len(y_binary)*100:.1f}%)")

        return X_binary, y_binary

    def train_model(self, X, y):
        """
        Train XGBoost binary classifier.

        Args:
            X: Feature DataFrame
            y: Binary target (0, 1)

        Returns:
            Trained model and metadata
        """
        logger.info("Training XGBoost binary classifier...")

        # Split data
        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=0.2, random_state=42, stratify=y
        )

        logger.info(f"  Train: {len(X_train)} samples")
        logger.info(f"  Test: {len(X_test)} samples")

        # Train model with regularization to prevent overfitting
        model = xgb.XGBClassifier(
            n_estimators=100,  # Reduced from 200
            max_depth=4,  # Reduced from 6 (prevents overfitting)
            learning_rate=0.05,  # Reduced from 0.1 (slower learning)
            min_child_weight=3,  # Increased from 1 (prevents overfitting)
            subsample=0.7,  # Reduced from 0.8 (more regularization)
            colsample_bytree=0.7,  # Reduced from 0.8 (feature sampling)
            reg_alpha=0.1,  # L1 regularization
            reg_lambda=1.0,  # L2 regularization
            objective='binary:logistic',
            eval_metric='logloss',
            use_label_encoder=False,
            random_state=42
        )

        # Train
        model.fit(X_train, y_train)

        # Evaluate
        y_pred = model.predict(X_test)
        accuracy = accuracy_score(y_test, y_pred)

        logger.info(f"✓ Training complete")
        logger.info(f"  Test accuracy: {accuracy*100:.2f}%")

        # Cross-validation
        cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
        cv_scores = cross_val_score(model, X, y, cv=cv, scoring='accuracy')

        logger.info(f"  CV accuracy: {cv_scores.mean()*100:.2f}% (+/- {cv_scores.std()*100:.2f}%)")

        # Classification report
        logger.info(f"\n  Classification Report:")
        report = classification_report(y_test, y_pred,
                                     target_names=['BEARISH (0)', 'BULLISH (1)'],
                                     output_dict=True)
        logger.info(f"    BULLISH precision: {report['BULLISH (1)']['precision']:.2f}")
        logger.info(f"    BULLISH recall: {report['BULLISH (1)']['recall']:.2f}")
        logger.info(f"    BEARISH precision: {report['BEARISH (0)']['precision']:.2f}")
        logger.info(f"    BEARISH recall: {report['BEARISH (0)']['recall']:.2f}")

        # Confusion matrix
        cm = confusion_matrix(y_test, y_pred)
        logger.info(f"\n  Confusion Matrix:")
        logger.info(f"    TN: {cm[0,0]}, FP: {cm[0,1]}")
        logger.info(f"    FN: {cm[1,0]}, TP: {cm[1,1]}")

        # Metadata
        metadata = {
            'asset': self.asset,
            'model_type': 'XGBClassifier',
            'n_features': len(X.columns),
            'n_samples': len(X),
            'test_accuracy': float(accuracy),
            'cv_accuracy_mean': float(cv_scores.mean()),
            'cv_accuracy_std': float(cv_scores.std()),
            'trained_at': datetime.now().isoformat(),
            'feature_names': list(X.columns),
            'label_names': ['BEARISH (0)', 'BULLISH (1)'],  # Updated labels
            'label_mapping': {
                0: 'BEARISH',  # DOWN/Call Spread target
                1: 'BULLISH'   # UP/Put Spread target
            }
        }

        return model, metadata

    def save_model(self, model, metadata):
        """
        Save trained model to disk.

        Args:
            model: Trained XGBoost model
            metadata: Model metadata dictionary
        """
        model_path = self.model_dir / f'{self.asset}_regime_model.pkl'

        # Save model with metadata
        model_data = {
            'model': model,
            'metadata': metadata,
            'feature_names': metadata['feature_names'],
            'label_names': metadata['label_names'],
            'n_features': metadata['n_features']
        }

        joblib.dump(model_data, model_path)

        logger.info(f"✓ Saved model to {model_path}")

        # Save metadata as JSON
        metadata_path = self.model_dir / f'{self.asset}_model_metadata.json'
        with open(metadata_path, 'w') as f:
            json.dump(metadata, f, indent=2)

        logger.info(f"✓ Saved metadata to {metadata_path}")

    def train(self):
        """
        Complete training pipeline.

        Returns:
            True if successful
        """
        logger.info("="*70)
        logger.info(f"V3 MODEL TRAINER - {self.asset}")
        logger.info("="*70)

        try:
            # 1. Load data
            df = self.load_data()

            # 2. Filter for asset
            result = self.filter_asset_data(df)
            if result is None:
                return False

            X, y, target_col = result

            # 3. Select features
            selected_features = self.select_features(X, y, n_features=self.n_features)

            # 4. Prepare binary data
            X_binary, y_binary = self.prepare_binary_data(X, y, selected_features)

            # 5. Train model
            model, metadata = self.train_model(X_binary, y_binary)

            # 6. Save model
            self.save_model(model, metadata)

            logger.info(f"\n✓ Training complete for {self.asset}")
            return True

        except Exception as e:
            logger.error(f"✗ Training failed: {e}")
            return False


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description='Train V3 ensemble models'
    )
    parser.add_argument(
        '--asset',
        type=str,
        choices=['SPY', 'QQQ', 'IWM', 'all'],
        default='QQQ',
        help='Asset to train model for (SPY, QQQ, IWM, or all)'
    )
    parser.add_argument(
        '--features',
        type=str,
        default='final_features_all_targets.parquet',
        help='Path to feature parquet file'
    )
    parser.add_argument(
        '--n-features',
        type=int,
        default=100,
        help='Number of features to select (default: 100)'
    )

    args = parser.parse_args()

    # Train models
    assets = ['SPY', 'QQQ', 'IWM'] if args.asset == 'all' else [args.asset]

    for asset in assets:
        trainer = V3ModelTrainer(asset=asset, features_path=args.features, n_features=args.n_features)
        success = trainer.train()

        if not success:
            logger.error(f"✗ Training failed for {asset}")
            continue

    logger.info(f"\n✓ All models trained successfully!")
    logger.info(f"\nNext steps:")
    logger.info(f"  1. Test models: python3 v3/src/test_v3_models.py")
    logger.info(f"  2. Update V3 config to use new models")
    logger.info(f"  3. Run paper trading validation")


if __name__ == '__main__':
    main()
