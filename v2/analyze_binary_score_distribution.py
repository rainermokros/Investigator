#!/usr/bin/env python3
"""
Score Distribution Analysis for Binary XGBoost Model

This script analyzes the probability score distribution on test data:
- Distribution of predicted probabilities by actual class
- Model calibration analysis
- Probability zone effectiveness
- Summary statistics

Usage:
  python3 v2/analyze_binary_score_distribution.py
"""

import pandas as pd
import numpy as np
import joblib
import matplotlib.pyplot as plt
import seaborn as sns
from datetime import datetime
from sklearn.calibration import calibration_curve
import warnings
warnings.filterwarnings('ignore')


def analyze_score_distribution():
    """Analyze and visualize score distribution for binary model."""

    print("="*70)
    print("BINARY MODEL SCORE DISTRIBUTION ANALYSIS")
    print("="*70)

    # 1. Load model
    print("\n1. Loading trained model...")

    model_data = joblib.load('v2/wheel_binary_classifier_v2.pkl')
    model = model_data['model']
    feature_names = model_data['feature_names']
    label_names = model_data['label_names']

    print(f"   ✓ Model loaded")
    print(f"   Features: {len(feature_names)}")

    # 2. Load data
    print("\n2. Loading data...")

    df = pd.read_parquet('features_with_binary_targets.parquet')
    target_col = 'wheel_target'
    feature_cols = [col for col in df.columns if col != target_col]

    print(f"   ✓ Data loaded: {df.shape}")

    # 3. Time-series split (same as training)
    print("\n3. Creating time-series split...")

    df_sorted = df.sort_index()
    X_sorted = df_sorted[feature_cols]
    y_sorted = df_sorted[target_col]

    split_idx = int(len(X_sorted) * 0.8)

    X_train = X_sorted.iloc[:split_idx]
    X_test = X_sorted.iloc[split_idx:]
    y_train = y_sorted.iloc[:split_idx]
    y_test = y_sorted.iloc[split_idx:]

    print(f"   Train: {X_train.shape[0]} samples")
    print(f"   Test:  {X_test.shape[0]} samples")

    # 4. Get predictions
    print("\n4. Generating predictions on test set...")

    X_test_top = X_test[feature_names]
    y_pred = model.predict(X_test_top)
    y_pred_proba = model.predict_proba(X_test_top)[:, 1]  # Probability of class 1 (UP)

    print(f"   ✓ Predictions generated")

    # 5. Create analysis DataFrame
    print("\n5. Creating analysis DataFrame...")

    results_df = pd.DataFrame({
        'actual': y_test.values,
        'predicted': y_pred,
        'prob_up': y_pred_proba,
        'prob_down': 1 - y_pred_proba
    })

    # Add zones
    results_df['zone'] = pd.cut(
        results_df['prob_up'],
        bins=[0, 0.4, 0.6, 1.0],
        labels=['DOWN (≤0.4)', 'SIDEWAYS (0.4-0.6)', 'UP (≥0.6)']
    )

    results_df['correct'] = (results_df['actual'] == results_df['predicted']).astype(int)

    print(f"   ✓ Analysis DataFrame created")

    # 6. Calculate statistics
    print("\n6. Calculating statistics...")

    # By actual class
    stats_by_class = results_df.groupby('actual')['prob_up'].agg([
        ('count', 'count'),
        ('mean_prob', 'mean'),
        ('median_prob', 'median'),
        ('std_prob', 'std'),
        ('min_prob', 'min'),
        ('max_prob', 'max')
    ])

    print("\n   Statistics by Actual Class:")
    print(f"   {'Class':<15} {'Count':<6} {'Mean':<6} {'Median':<6} {'Std':<6} {'Min':<6} {'Max':<6}")
    print(f"   {'-'*60}")
    for actual_class in [0, 1]:
        row = stats_by_class.loc[actual_class]
        label = "DOWN (CALL)" if actual_class == 0 else "UP (PUT)"
        print(f"   {label:<15} {int(row['count']):<6} {row['mean_prob']:.4f}  {row['median_prob']:.4f}  {row['std_prob']:.4f}  {row['min_prob']:.4f}  {row['max_prob']:.4f}")

    # By zone
    stats_by_zone = results_df.groupby('zone').agg({
        'correct': ['count', 'sum', 'mean'],
        'prob_up': ['mean', 'median']
    })

    print("\n   Statistics by Probability Zone:")
    print(f"   {'Zone':<20} {'Count':<6} {'Correct':<8} {'Accuracy':<10} {'Mean Prob':<10}")
    print(f"   {'-'*70}")
    for zone in ['DOWN (≤0.4)', 'SIDEWAYS (0.4-0.6)', 'UP (≥0.6)']:
        if zone in stats_by_zone.index:
            row = stats_by_zone.loc[zone]
            count = int(row[('correct', 'count')])
            correct = int(row[('correct', 'sum')])
            accuracy = row[('correct', 'mean')]
            mean_prob = row[('prob_up', 'mean')]
            print(f"   {zone:<20} {count:<6} {correct:<8} {accuracy*100:5.1f}%      {mean_prob:.4f}")

    # 7. Create visualization
    print("\n7. Creating visualization...")

    fig = plt.figure(figsize=(16, 12))

    # 7a. Histogram of probabilities by actual class
    ax1 = plt.subplot(2, 2, 1)

    for actual_class in [0, 1]:
        label = "Actual DOWN" if actual_class == 0 else "Actual UP"
        data = results_df[results_df['actual'] == actual_class]['prob_up']
        ax1.hist(data, bins=20, alpha=0.6, label=label, density=True, edgecolor='black')

    ax1.axvline(0.4, color='red', linestyle='--', linewidth=2, label='DOWN threshold')
    ax1.axvline(0.6, color='green', linestyle='--', linewidth=2, label='UP threshold')
    ax1.set_xlabel('Predicted Probability of UP', fontsize=11)
    ax1.set_ylabel('Density', fontsize=11)
    ax1.set_title('Probability Distribution by Actual Class', fontsize=13, fontweight='bold')
    ax1.legend(loc='upper right')
    ax1.grid(alpha=0.3)

    # 7b. Box plot by actual class
    ax2 = plt.subplot(2, 2, 2)

    data_to_plot = [
        results_df[results_df['actual'] == 0]['prob_up'].values,
        results_df[results_df['actual'] == 1]['prob_up'].values
    ]

    bp = ax2.boxplot(data_to_plot, labels=['Actual DOWN', 'Actual UP'],
                     patch_artist=True, widths=0.6)

    colors = ['#ff9999', '#99cc99']
    for patch, color in zip(bp['boxes'], colors):
        patch.set_facecolor(color)

    ax2.axhline(0.4, color='red', linestyle='--', linewidth=1, alpha=0.5)
    ax2.axhline(0.6, color='green', linestyle='--', linewidth=1, alpha=0.5)
    ax2.set_ylabel('Predicted Probability of UP', fontsize=11)
    ax2.set_title('Probability Distribution Box Plot', fontsize=13, fontweight='bold')
    ax2.grid(alpha=0.3, axis='y')

    # 7c. Calibration curve
    ax3 = plt.subplot(2, 2, 3)

    prob_true, prob_pred = calibration_curve(results_df['actual'],
                                              results_df['prob_up'],
                                              n_bins=10)

    ax3.plot([0, 1], [0, 1], 'k--', label='Perfect calibration', linewidth=2)
    ax3.plot(prob_pred, prob_true, 'o-', label='Model', linewidth=2, markersize=8)
    ax3.fill_between(prob_pred, 0, prob_true, alpha=0.2)

    ax3.set_xlabel('Mean Predicted Probability', fontsize=11)
    ax3.set_ylabel('True Probability (Actual Frequency)', fontsize=11)
    ax3.set_title('Calibration Curve', fontsize=13, fontweight='bold')
    ax3.legend(loc='lower right')
    ax3.grid(alpha=0.3)
    ax3.set_xlim([0, 1])
    ax3.set_ylim([0, 1])

    # 7d. Zone analysis bar chart
    ax4 = plt.subplot(2, 2, 4)

    zones = ['DOWN (≤0.4)', 'SIDEWAYS (0.4-0.6)', 'UP (≥0.6)']
    zone_counts = []
    zone_accuracies = []

    for zone in zones:
        if zone in stats_by_zone.index:
            row = stats_by_zone.loc[zone]
            zone_counts.append(int(row[('correct', 'count')]))
            zone_accuracies.append(row[('correct', 'mean')] * 100)
        else:
            zone_counts.append(0)
            zone_accuracies.append(0)

    x = np.arange(len(zones))
    width = 0.35

    ax4_twin = ax4.twinx()

    bars1 = ax4.bar(x - width/2, zone_counts, width, label='Count',
                    color='steelblue', alpha=0.7)
    bars2 = ax4_twin.bar(x + width/2, zone_accuracies, width, label='Accuracy',
                         color='coral', alpha=0.7)

    ax4.set_xlabel('Probability Zone', fontsize=11)
    ax4.set_ylabel('Count', fontsize=11, color='steelblue')
    ax4_twin.set_ylabel('Accuracy (%)', fontsize=11, color='coral')
    ax4.set_title('Zone Analysis: Count and Accuracy', fontsize=13, fontweight='bold')
    ax4.set_xticks(x)
    ax4.set_xticklabels(zones, rotation=15, ha='right')
    ax4.legend(loc='upper left')
    ax4_twin.legend(loc='upper right')
    ax4.grid(alpha=0.3, axis='y')

    # Add count labels on bars
    for i, (bar, acc) in enumerate(zip(bars1, bars2)):
        height = bar.get_height()
        if height > 0:
            ax4.text(bar.get_x() + bar.get_width()/2., height,
                    f'{int(height)}',
                    ha='center', va='bottom', fontsize=9)
        height = acc.get_height()
        if height > 0:
            ax4_twin.text(acc.get_x() + acc.get_width()/2., height,
                         f'{height:.1f}%',
                         ha='center', va='bottom', fontsize=9)

    plt.tight_layout()

    output_path = 'binary_score_distribution.png'
    plt.savefig(output_path, dpi=150, bbox_inches='tight')
    print(f"   ✓ Saved visualization to {output_path}")

    # 8. Save detailed statistics
    print("\n8. Saving detailed statistics...")

    stats_path = 'binary_score_analysis.txt'
    with open(stats_path, 'w') as f:
        f.write("BINARY MODEL SCORE DISTRIBUTION ANALYSIS\n")
        f.write("="*70 + "\n\n")
        f.write(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"Test Samples: {len(results_df)}\n\n")

        f.write("STATISTICS BY ACTUAL CLASS\n")
        f.write("-"*70 + "\n")
        for actual_class in [0, 1]:
            row = stats_by_class.loc[actual_class]
            label = "DOWN (CALL)" if actual_class == 0 else "UP (PUT)"
            f.write(f"\n{label}:\n")
            f.write(f"  Count:        {int(row['count'])}\n")
            f.write(f"  Mean Prob:    {row['mean_prob']:.4f}\n")
            f.write(f"  Median Prob:  {row['median_prob']:.4f}\n")
            f.write(f"  Std Prob:     {row['std_prob']:.4f}\n")
            f.write(f"  Min Prob:     {row['min_prob']:.4f}\n")
            f.write(f"  Max Prob:     {row['max_prob']:.4f}\n")

        f.write("\n\nSTATISTICS BY PROBABILITY ZONE\n")
        f.write("-"*70 + "\n")
        for zone in zones:
            if zone in stats_by_zone.index:
                row = stats_by_zone.loc[zone]
                count = int(row[('correct', 'count')])
                correct = int(row[('correct', 'sum')])
                accuracy = row[('correct', 'mean')]
                mean_prob = row[('prob_up', 'mean')]
                f.write(f"\n{zone}:\n")
                f.write(f"  Count:         {count}\n")
                f.write(f"  Correct:       {correct}\n")
                f.write(f"  Accuracy:      {accuracy*100:.2f}%\n")
                f.write(f"  Mean Prob:     {mean_prob:.4f}\n")

        # Calibration analysis
        f.write("\n\nCALIBRATION ANALYSIS\n")
        f.write("-"*70 + "\n")
        f.write("\nPredicted Prob Bin | True Frequency | Sample Size\n")
        f.write("-"*70 + "\n")
        for i in range(len(prob_pred)):
            bin_start = i / 10
            bin_end = (i + 1) / 10
            bin_count = len(results_df[(results_df['prob_up'] >= bin_start) &
                                      (results_df['prob_up'] < bin_end)])
            f.write(f"{bin_start:.1f} - {bin_end:.1f}       | {prob_true[i]:.3f}         | {bin_count}\n")

        f.write("\n\nKEY INSIGHTS\n")
        f.write("-"*70 + "\n")

        # Model bias
        mean_prob_down = stats_by_class.loc[0, 'mean_prob']
        mean_prob_up = stats_by_class.loc[1, 'mean_prob']

        if mean_prob_down > 0.5:
            f.write(f"\n⚠ Model has UP BIAS:\n")
            f.write(f"  - Actual DOWN weeks have mean UP probability of {mean_prob_down:.2%}\n")
            f.write(f"  - Model tends to over-predict UP\n")
        else:
            f.write(f"\n✓ Model is well-calibrated for DOWN:\n")
            f.write(f"  - Actual DOWN weeks have mean UP probability of {mean_prob_down:.2%}\n")

        # Zone effectiveness
        f.write(f"\nZONE EFFECTIVENESS:\n")
        for zone in zones:
            if zone in stats_by_zone.index:
                row = stats_by_zone.loc[zone]
                accuracy = row[('correct', 'mean')] * 100
                count = int(row[('correct', 'count')])
                if accuracy > 60:
                    f.write(f"  ✓ {zone}: {accuracy:.1f}% accuracy (GOOD)\n")
                elif accuracy < 45:
                    f.write(f"  ✗ {zone}: {accuracy:.1f}% accuracy (POOR)\n")
                else:
                    f.write(f"  • {zone}: {accuracy:.1f}% accuracy (RANDOM)\n")

        # Recommendations
        f.write(f"\n\nTRADING RECOMMENDATIONS\n")
        f.write("-"*70 + "\n")

        down_zone_acc = stats_by_zone.loc['DOWN (≤0.4)', ('correct', 'mean')] * 100 if 'DOWN (≤0.4)' in stats_by_zone.index else 0
        up_zone_acc = stats_by_zone.loc['UP (≥0.6)', ('correct', 'mean')] * 100 if 'UP (≥0.6)' in stats_by_zone.index else 0

        if down_zone_acc > 60:
            f.write(f"\n✓ DOWN zone (≤0.4) is reliable: {down_zone_acc:.1f}% accuracy\n")
            f.write(f"  → Confidently sell CALLs when prob ≤ 0.4\n")
        else:
            f.write(f"\n⚠ DOWN zone (≤0.4) is weak: {down_zone_acc:.1f}% accuracy\n")
            f.write(f"  → Consider lowering threshold to ≤0.3\n")

        if up_zone_acc > 60:
            f.write(f"\n✓ UP zone (≥0.6) is reliable: {up_zone_acc:.1f}% accuracy\n")
            f.write(f"  → Confidently sell PUTs when prob ≥ 0.6\n")
        else:
            f.write(f"\n⚠ UP zone (≥0.6) is weak: {up_zone_acc:.1f}% accuracy\n")
            f.write(f"  → Consider raising threshold to ≥0.7\n")

        sideways_count = int(stats_by_zone.loc['SIDEWAYS (0.4-0.6)', ('correct', 'count')]) if 'SIDEWAYS (0.4-0.6)' in stats_by_zone.index else 0
        if sideways_count > 0:
            f.write(f"\n⚠ SIDEWAYS zone (0.4-0.6): {sideways_count} predictions\n")
            f.write(f"  → These are uncertain predictions\n")
            f.write(f"  → Consider reducing position size or staying in CASH\n")

    print(f"   ✓ Saved statistics to {stats_path}")

    # 9. Summary
    print("\n" + "="*70)
    print("SUMMARY")
    print("="*70)

    print(f"\nTest Samples: {len(results_df)}")
    print(f"Overall Accuracy: {results_df['correct'].mean()*100:.1f}%")

    print(f"\nBy Actual Class:")
    for actual_class in [0, 1]:
        label = "DOWN" if actual_class == 0 else "UP"
        mean_prob = stats_by_class.loc[actual_class, 'mean_prob']
        print(f"  {label}: Mean UP prob = {mean_prob:.2%}")

    print(f"\nBy Zone:")
    for zone in zones:
        if zone in stats_by_zone.index:
            row = stats_by_zone.loc[zone]
            count = int(row[('correct', 'count')])
            accuracy = row[('correct', 'mean')] * 100
            print(f"  {zone}: {count} predictions, {accuracy:.1f}% accuracy")

    print(f"\nFiles Created:")
    print(f"  1. {output_path}")
    print(f"  2. {stats_path}")

    print("\n" + "="*70 + "\n")

    return results_df, stats_by_class, stats_by_zone


if __name__ == '__main__':
    results_df, stats_by_class, stats_by_zone = analyze_score_distribution()

    print("✓ Analysis complete!")
