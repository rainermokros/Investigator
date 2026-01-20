
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import os

class FeatureTypeDetector:
    def detect_feature_type(self, feature_series, unique_threshold=20):
        """
        Determine if feature is continuous or discrete
        
        Parameters:
        - feature_series: pandas Series
        - unique_threshold: max unique values for discrete (default: 20)
        
        Returns: 'continuous' or 'discrete'
        """
        n_unique = feature_series.nunique()
        if n_unique <= unique_threshold and feature_series.dtype in ['object', 'category']:
            return 'discrete'
        else:
            return 'continuous'

class BinningEngine:
    def bin_continuous(self, feature_series, target_series, n_buckets=20):
        """
        Create 5% quantile bins for continuous features
        Returns: binned_feature, bin_edges
        """
        # Using qcut for quantile-based binning
        binned_feature, bin_edges = pd.qcut(feature_series, q=n_buckets, retbins=True, labels=False, duplicates='drop')
        return binned_feature, bin_edges
        
    def bin_discrete(self, feature_series, target_series, min_category_size=0.05):
        """
        Group rare categories for discrete features
        Returns: grouped_feature, category_mapping
        """
        # Calculate category frequencies
        freq = feature_series.value_counts(normalize=True)
        
        # Identify rare categories
        rare_categories = freq[freq < min_category_size].index
        
        # Group rare categories into 'Other'
        grouped_feature = feature_series.replace(rare_categories, 'Other')
        
        # Create a mapping for reference
        category_mapping = {cat: 'Other' for cat in rare_categories}
        
        return grouped_feature, category_mapping

def preprocess_discrete_feature(feature_series, target_series, min_prevalence=0.05):
    """
    Steps for discrete feature preprocessing:
    1. Calculate category frequencies
    2. Group categories with prevalence < min_prevalence into 'Other'
    3. Ensure minimum category size for stable WoE calculation
    4. Return processed feature and category mapping
    """
    # Calculate category frequencies
    category_counts = feature_series.value_counts()
    category_prevalence = category_counts / len(feature_series)

    # Identify categories with prevalence less than min_prevalence
    small_categories = category_prevalence[category_prevalence < min_prevalence].index.tolist()

    # Group small categories into a new 'Other' category
    processed_feature = feature_series.apply(lambda x: 'Other' if x in small_categories else x)

    # Create the category mapping
    category_mapping = {category: ('Other' if category in small_categories else category) for category in feature_series.unique()}
    
    return processed_feature, category_mapping

def calculate_woe(binned_feature, target_series, bin_info):
    """
    Calculate WoE for each bin/category
    """
    # Combine binned feature and target into a DataFrame
    df = pd.DataFrame({'bin': binned_feature, 'target': target_series})

    # Calculate total events and non-events
    total_events = df['target'].sum()
    total_non_events = len(df) - total_events

    # Group by bin and calculate counts
    grouped = df.groupby('bin')['target'].agg(['count', 'sum'])
    grouped.columns = ['count', 'events']
    grouped['non_events'] = grouped['count'] - grouped['events']

    # Calculate percentages
    grouped['pct_events'] = grouped['events'] / total_events
    grouped['pct_non_events'] = grouped['non_events'] / total_non_events

    # Calculate WoE, handling division by zero
    grouped['woe'] = np.log((grouped['pct_non_events'] + 0.0001) / (grouped['pct_events'] + 0.0001))
    
    # Map bin_info to the grouped DataFrame
    if isinstance(bin_info, dict):  # Discrete feature
        grouped['bin_range'] = grouped.index.map(lambda x: bin_info.get(x, x))
    else:  # Continuous feature
        bin_labels = [f'{bin_info[i]}-{bin_info[i+1]}' for i in range(len(bin_info)-1)]
        bin_mapping = {i: bin_labels[i] for i in range(len(bin_labels))}
        grouped['bin_range'] = grouped.index.map(bin_mapping)

    return grouped.reset_index()


def automated_risk_segmentation(woe_df, feature_type, min_neutral_size=10):
    """
    Core algorithm for finding Bad/Neutral/Good groups based on consecutive buckets.
    """
    if woe_df.empty:
        return {'bad': [], 'neutral': [], 'good': []}

    # Sort by feature value for continuous, by WoE for discrete
    if feature_type == 'continuous':
        woe_df['sort_key'] = woe_df['bin_range'].apply(lambda x: float(x.split('-')[0]))
        woe_df = woe_df.sort_values('sort_key').reset_index(drop=True)
    else:
        woe_df = woe_df.sort_values('woe').reset_index(drop=True)

    # Find starting point (bin with WoE closest to 0)
    start_idx = woe_df['woe'].abs().idxmin()

    # Expand neutral zone to at least min_neutral_size
    neutral_indices = [start_idx]
    left_idx, right_idx = start_idx - 1, start_idx + 1

    while len(neutral_indices) < min_neutral_size:
        if left_idx < 0 and right_idx >= len(woe_df):
            break
        
        # Add from both sides, if available
        if right_idx < len(woe_df):
            neutral_indices.append(right_idx)
            right_idx += 1
        if len(neutral_indices) < min_neutral_size and left_idx >= 0:
            neutral_indices.append(left_idx)
            left_idx -= 1
            
    neutral_zone = woe_df.loc[neutral_indices]
    neutral_woe = neutral_zone['woe'].mean()

    # Group remaining buckets
    lower_group_indices = [i for i in woe_df.index if i < min(neutral_indices)]
    upper_group_indices = [i for i in woe_df.index if i > max(neutral_indices)]
    
    lower_group = woe_df.loc[lower_group_indices]
    upper_group = woe_df.loc[upper_group_indices]

    bad_group, good_group = [], []

    # Classify lower group
    if not lower_group.empty:
        lower_woe = lower_group['woe'].mean()
        if lower_woe < neutral_woe:
            bad_group.extend(lower_group.to_dict('records'))
        else:
            good_group.extend(lower_group.to_dict('records'))

    # Classify upper group
    if not upper_group.empty:
        upper_woe = upper_group['woe'].mean()
        if upper_woe < neutral_woe:
            bad_group.extend(upper_group.to_dict('records'))
        else:
            good_group.extend(upper_group.to_dict('records'))

    return {
        'bad': bad_group,
        'neutral': neutral_zone.to_dict('records'),
        'good': good_group
    }

def calculate_information_value(risk_groups):
    """
    Calculate Information Value from risk groups
    """
    iv = 0
    for group_name, group_data in risk_groups.items():
        for bin_data in group_data:
            iv += (bin_data['pct_non_events'] - bin_data['pct_events']) * bin_data['woe']
    return iv

def create_woe_mapping(risk_groups):
    """
    Create a WoE mapping from the risk groups
    """
    woe_mapping = {}
    for group_name, group_data in risk_groups.items():
        for bin_data in group_data:
            woe_mapping[bin_data['bin_range']] = bin_data['woe']
    return woe_mapping

def manual_risk_segmentation(woe_df, feature_type, rules):
    """
    Manually segments features based on provided rules.
    """
    bad_group, neutral_group, good_group = [], [], []

    if feature_type == 'continuous':
        woe_df['lower_bound'] = woe_df['bin_range'].apply(lambda x: float(x.split('-')[0]))
        woe_df['upper_bound'] = woe_df['bin_range'].apply(lambda x: float(x.split('-')[1]))
        
        for _, row in woe_df.iterrows():
            if 'bad' in rules and row['lower_bound'] >= rules['bad'][0] and row['upper_bound'] <= rules['bad'][1]:
                bad_group.append(row.to_dict())
            elif 'good' in rules and row['lower_bound'] >= rules['good'][0] and row['upper_bound'] <= rules['good'][1]:
                good_group.append(row.to_dict())
            elif 'neutral' in rules and row['lower_bound'] >= rules['neutral'][0] and row['upper_bound'] <= rules['neutral'][1]:
                neutral_group.append(row.to_dict())
            # Handle multiple neutral zones
            elif 'neutral2' in rules and row['lower_bound'] >= rules['neutral2'][0] and row['upper_bound'] <= rules['neutral2'][1]:
                neutral_group.append(row.to_dict())

    else: # discrete
        for _, row in woe_df.iterrows():
            if 'bad' in rules and row['bin_range'] in rules['bad']:
                bad_group.append(row.to_dict())
            elif 'good' in rules and row['bin_range'] in rules['good']:
                good_group.append(row.to_dict())
            elif 'neutral' in rules and row['bin_range'] in rules['neutral']:
                neutral_group.append(row.to_dict())

    # Assign remaining to a default group if necessary (e.g., neutral)
    all_assigned_bins = [b['bin_range'] for g in [bad_group, neutral_group, good_group] for b in g]
    for _, row in woe_df.iterrows():
        if row['bin_range'] not in all_assigned_bins:
            if 'default' in rules:
                if rules['default'] == 'bad': bad_group.append(row.to_dict())
                elif rules['default'] == 'good': good_group.append(row.to_dict())
                else: neutral_group.append(row.to_dict())
            else:
                 neutral_group.append(row.to_dict())


    return {'bad': bad_group, 'neutral': neutral_group, 'good': good_group}

def process_feature(feature_data, target_data, feature_name, manual_overrides=None):
    """
    Unified processor for both continuous and discrete features
    """
    # Step 0: Detect feature type
    detector = FeatureTypeDetector()
    feature_type = detector.detect_feature_type(feature_data)

    # Step 1: Binning based on feature type
    binner = BinningEngine()
    if feature_type == 'continuous':
        binned_feature, bin_info = binner.bin_continuous(
            feature_data, target_data
        )
    else:  # discrete
        binned_feature, bin_info = binner.bin_discrete(
            feature_data, target_data
        )
    
    # Step 2: Calculate WoE for each bin/category
    woe_df = calculate_woe(binned_feature, target_data, bin_info)
    
    # Step 3: Risk segmentation
    if manual_overrides and feature_name in manual_overrides:
        risk_groups = manual_risk_segmentation(woe_df, feature_type, manual_overrides[feature_name])
    else:
        risk_groups = automated_risk_segmentation(woe_df, feature_type)
    
    # Step 4: Calculate Information Value
    iv_score = calculate_information_value(risk_groups)
    
    return {
        'feature_name': feature_name,
        'feature_type': feature_type,
        'risk_groups': risk_groups,
        'iv_score': iv_score,
        'woe_mapping': create_woe_mapping(risk_groups)
    }

class AutomatedFeatureAnalyzer:
    def __init__(self, config=None):
        self.config = config or self.get_default_config()

    def get_default_config(self):
        return {
            'binning': {
                'continuous': {'n_buckets': 20, 'min_bin_size': 0.05},
                'discrete': {'min_category_size': 0.05, 'max_categories': 10}
            },
            'woe_calculation': {'zero_correction': 0.0001, 'min_events_per_bin': 10},
            'risk_segmentation': {'target_event_percentage': 0.5, 'tolerance': 0.05, 'max_neutral_size': 0.7, 'min_neutral_size': 10},
            'iv_interpretation': {'useless': 0.02, 'weak': 0.1, 'medium': 0.3, 'strong': 0.5}
        }

    def analyze_features(self, X, y, manual_overrides=None):
        results = []
        for feature_name in X.columns:
            feature_result = process_feature(X[feature_name], y, feature_name, manual_overrides)
            feature_result['strength'] = self.interpret_iv(feature_result['iv_score'])
            results.append(feature_result)
        
        # Sort results by IV score
        results.sort(key=lambda x: x['iv_score'], reverse=True)
        return results

    def interpret_iv(self, iv_score):
        iv_config = self.config['iv_interpretation']
        if iv_score < iv_config['useless']: return 'useless'
        if iv_score < iv_config['weak']: return 'weak'
        if iv_score < iv_config['medium']: return 'medium'
        if iv_score < iv_config['strong']: return 'strong'
        return 'suspicious'

    def generate_report(self, analysis_results):
        report_data = []
        for i, result in enumerate(analysis_results):
            bad_pct = sum(b['count'] for b in result['risk_groups']['bad']) / sum(b['count'] for g in result['risk_groups'].values() for b in g) * 100
            neutral_pct = sum(b['count'] for b in result['risk_groups']['neutral']) / sum(b['count'] for g in result['risk_groups'].values() for b in g) * 100
            good_pct = sum(b['count'] for b in result['risk_groups']['good']) / sum(b['count'] for g in result['risk_groups'].values() for b in g) * 100
            
            report_data.append({
                'rank': i + 1,
                'feature_name': result['feature_name'],
                'feature_type': result['feature_type'],
                'iv_score': result['iv_score'],
                'strength': result['strength'],
                'bad_%': bad_pct,
                'neutral_%': neutral_pct,
                'good_%': good_pct
            })
        return pd.DataFrame(report_data)

    def get_woe_mappings(self, analysis_results):
        mappings = {}
        for result in analysis_results:
            mappings[result['feature_name']] = result['woe_mapping']
        return mappings

    def plot_feature_detail(self, feature_result, target_rate, output_dir='analysis_plots'):
        """
        Generates and saves a detailed plot for a single feature's analysis.
        """
        if not os.path.exists(output_dir):
            os.makedirs(output_dir)

        feature_name = feature_result['feature_name']
        woe_df = pd.DataFrame([bin_data for group in feature_result['risk_groups'].values() for bin_data in group])
        
        if woe_df.empty:
            print(f"Skipping plot for {feature_name} as no data is available.")
            return

        if feature_result['feature_type'] == 'continuous':
            woe_df['sort_key'] = woe_df['bin_range'].apply(lambda x: float(x.split('-')[0]))
            woe_df = woe_df.sort_values('sort_key')
        else:
            woe_df = woe_df.sort_values('woe')

        colors = []
        for _, row in woe_df.iterrows():
            if row['bin_range'] in [b['bin_range'] for b in feature_result['risk_groups']['bad']]:
                colors.append('red')
            elif row['bin_range'] in [b['bin_range'] for b in feature_result['risk_groups']['neutral']]:
                colors.append('gray')
            else:
                colors.append('green')

        plt.figure(figsize=(12, 7))
        plt.bar(woe_df['bin_range'], woe_df['woe'], color=colors)
        plt.axhline(y=target_rate, color='r', linestyle='--', label=f'Overall Target Rate ({target_rate:.2f})')
        
        for i, row in woe_df.iterrows():
            plt.text(i, row['woe'], str(row['events']), ha='center', va='bottom' if row['woe'] >= 0 else 'top')

        plt.title(f'Detailed WoE Analysis for {feature_name} (IV: {feature_result["iv_score"]:.4f})')
        plt.xlabel('Bins' if feature_result['feature_type'] == 'continuous' else 'Categories')
        plt.ylabel('Weight of Evidence (WoE)')
        plt.xticks(rotation=45, ha='right')
        plt.legend()
        plt.grid(axis='y', linestyle='--', alpha=0.7)
        plt.tight_layout()
        
        plot_path = os.path.join(output_dir, f'{feature_name}_woe_detail.png')
        plt.savefig(plot_path)
        plt.close()
        print(f"Saved detail plot for {feature_name} to {plot_path}")

    def plot_feature_summary(self, feature_result, target_rate, output_dir='analysis_plots'):
        """
        Generates and saves a summary plot for a single feature's analysis.
        """
        if not os.path.exists(output_dir):
            os.makedirs(output_dir)

        feature_name = feature_result['feature_name']
        
        summary_data = {}
        xtick_labels = {}
        for group_name, group_data in feature_result['risk_groups'].items():
            if group_data:
                summary_data[group_name] = np.mean([b['woe'] for b in group_data])
                if feature_result['feature_type'] == 'continuous':
                    min_val = min([float(b['bin_range'].split('-')[0]) for b in group_data])
                    max_val = max([float(b['bin_range'].split('-')[1]) for b in group_data])
                    xtick_labels[group_name] = f"{group_name}\n({min_val:.1f} - {max_val:.1f})"
                else:
                    categories = [b['bin_range'] for b in group_data]
                    xtick_labels[group_name] = f"{group_name}\n({', '.join(categories)})"
            else:
                summary_data[group_name] = 0
                xtick_labels[group_name] = group_name

        groups = ['bad', 'neutral', 'good']
        avg_woes = [summary_data.get(g, 0) for g in groups]
        colors = ['red', 'gray', 'green']
        final_xtick_labels = [xtick_labels.get(g, g) for g in groups]

        plt.figure(figsize=(10, 7))
        bars = plt.bar(groups, avg_woes, color=colors)
        plt.axhline(y=target_rate, color='r', linestyle='--', label=f'Overall Target Rate ({target_rate:.2f})')
        
        for bar in bars:
            yval = bar.get_height()
            plt.text(bar.get_x() + bar.get_width()/2.0, yval, f'{yval:.2f}', va='bottom' if yval >=0 else 'top')

        plt.xticks(groups, final_xtick_labels)
        plt.title(f'Summary WoE Analysis for {feature_name} (IV: {feature_result["iv_score"]:.4f})')
        plt.xlabel('Risk Groups')
        plt.ylabel('Average Weight of Evidence (WoE)')
        plt.legend()
        plt.grid(axis='y', linestyle='--', alpha=0.7)
        plt.tight_layout()
        
        plot_path = os.path.join(output_dir, f'{feature_name}_woe_summary.png')
        plt.savefig(plot_path)
        plt.close()
        print(f"Saved summary plot for {feature_name} to {plot_path}")


def apply_woe_transformation(X, woe_mappings):
    X_woe = X.copy()
    for feature_name, mapping in woe_mappings.items():
        if feature_name in X_woe.columns:
            # For continuous features, we need to map the values to the correct bin
            if isinstance(X_woe[feature_name].dtype, (int, float)):
                # This part is complex as it requires binning the new data according to the original bins.
                # This is a simplified version and might need a more robust implementation.
                # For now, we assume the mapping keys are the bins themselves.
                pass # Needs a robust implementation for continuous features
            
            X_woe[feature_name] = X_woe[feature_name].map(mapping)
    return X_woe

