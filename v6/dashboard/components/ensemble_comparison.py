"""
Ensemble Comparison Dashboard Component

This module provides Streamlit dashboard components for visualizing
ensemble model performance vs individual models.

Key features:
- display_ensemble_comparison(): Side-by-side model comparison
- Accuracy, AUC, precision, recall metrics with highlighting
- Ensemble improvement percentage display
- Per-regime performance breakdown
- Feature importance heatmap
"""

from datetime import datetime
from typing import Dict, List, Optional

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from deltalake import DeltaTable
from loguru import logger


def display_ensemble_comparison(
    performance_table_path: str = "data/lake/ensemble_performance",
    feature_importance_table_path: str = "data/lake/ensemble_feature_importance",
    hours_back: int = 168,
) -> None:
    """
    Display ensemble model comparison dashboard.

    Shows:
    - Ensemble vs individual model metrics (accuracy, AUC, precision, recall)
    - Ensemble improvement percentage with color coding
    - Per-regime performance breakdown
    - Accuracy over time line chart
    - Feature importance heatmap

    Args:
        performance_table_path: Path to ensemble performance Delta Lake table
        feature_importance_table_path: Path to feature importance Delta Lake table
        hours_back: Hours of historical data to display (default 168 = 1 week)
    """
    st.subheader("🤖 Ensemble Model Comparison")

    # Load performance data
    performance_data = _load_performance_data(performance_table_path, hours_back)

    if performance_data.empty:
        st.info("""
        **No ensemble performance data available.**

        To populate this dashboard:
        1. Train individual XGBoost models (bull_market, bear_market, all_features)
        2. Run ensemble predictions with VotingEnsemble
        3. Log performance using EnsemblePerformanceTracker

        See: v6/src/v6/ensemble/ for implementation.
        """)
        return

    # Get latest metrics
    latest_metrics = performance_data.sort_values("timestamp").groupby("model_name").last()

    # Check for ensemble data
    has_ensemble = any("ensemble" in name.lower() for name in latest_metrics.index)

    if not has_ensemble:
        st.warning("""
        **No ensemble model data found.**

        Individual model metrics are shown below, but ensemble comparison
        requires running VotingEnsemble predictions.
        """)
    else:
        # Show ensemble improvement summary
        _display_ensemble_summary(latest_metrics)

    st.markdown("---")

    # Model comparison charts
    tab1, tab2, tab3 = st.tabs([
        "📊 Model Comparison",
        "📈 Accuracy Over Time",
        "🔥 Feature Importance"
    ])

    with tab1:
        _display_model_comparison_chart(latest_metrics)

    with tab2:
        _display_accuracy_timeline(performance_data)

    with tab3:
        _display_feature_importance(feature_importance_table_path, hours_back)

    # Per-regime performance
    st.markdown("---")
    _display_per_regime_performance(performance_data)

    # Interpretation guide
    with st.expander("📖 How to Interpret Ensemble Metrics"):
        st.markdown("""
        **Ensemble Accuracy:**
        - Percentage of correct predictions from the ensemble model
        - Higher is better (target: >66% from baseline 62-65%)
        - Should be >= best individual model for value

        **Ensemble Improvement:**
        - Percentage gain/loss vs best individual model
        - **Green (>2%)**: Significant improvement
        - **Yellow (0-2%)**: Marginal improvement
        - **Red (<0%)**: Ensemble underperforms (investigate)

        **Per-Regime Performance:**
        - Bull market: Ensemble weights bull_market_model higher
        - Bear market: Ensemble weights bear_market_model higher
        - Neutral: Uniform weighting across models

        **Feature Importance:**
        - Top features that drive predictions
        - Compare across models to understand diversity
        - Similar features = models not diverse = consider dropping one

        **Usage:**
        - Use ensemble improvement to validate model selection
        - If ensemble < best individual, skip complex stacking
        - Monitor per-regime performance for regime-specific tuning
        """)


def _display_ensemble_summary(latest_metrics: pd.DataFrame) -> None:
    """Display ensemble improvement summary at top."""
    ensemble_row = None
    individual_rows = []

    for model_name, row in latest_metrics.iterrows():
        if "ensemble" in model_name.lower():
            ensemble_row = row
        else:
            individual_rows.append(row)

    if ensemble_row is None or not individual_rows:
        return

    # Find best individual
    best_individual = max(individual_rows, key=lambda r: r["accuracy"])
    ensemble_acc = ensemble_row["accuracy"]
    best_acc = best_individual["accuracy"]

    # Calculate improvement
    if best_acc > 0:
        improvement_pct = (ensemble_acc - best_acc) / best_acc * 100
    else:
        improvement_pct = 0.0

    # Determine color
    if improvement_pct > 2.0:
        color = "🟢"
    elif improvement_pct >= 0:
        color = "🟡"
    else:
        color = "🔴"

    # Display summary
    col1, col2, col3 = st.columns(3)

    with col1:
        st.metric(
            label="Ensemble Accuracy",
            value=f"{ensemble_acc:.1%}",
            help="Overall accuracy of the voting ensemble"
        )

    with col2:
        st.metric(
            label="Best Individual",
            value=f"{best_acc:.1%}",
            help=f"Best accuracy among individual models: {best_individual.name}"
        )

    with col3:
        delta = f"{improvement_pct:+.1f}%" if improvement_pct != 0 else "0.0%"
        st.metric(
            label="Ensemble Improvement",
            value=delta,
            help="Percentage gain vs best individual model",
            delta_color="normal" if improvement_pct >= 0 else "inverse"
        )

    # Status message
    if improvement_pct > 2.0:
        st.success(f"{color} **Ensemble outperforms individual models by {improvement_pct:.1f}%**")
    elif improvement_pct >= 0:
        st.info(f"{color} **Ensemble matches individual models** (+{improvement_pct:.1f}%)")
    else:
        st.warning(f"{color} **Ensemble underperforms best individual** ({improvement_pct:.1f}%)")


def _display_model_comparison_chart(latest_metrics: pd.DataFrame) -> None:
    """Display bar chart comparing models across metrics."""
    st.markdown("### Model Metrics Comparison")

    # Melt for plotting
    metrics_to_plot = ["accuracy", "precision", "recall", "f1", "auc"]
    plot_df = latest_metrics.reset_index()[["model_name"] + metrics_to_plot]
    plot_df = plot_df.melt(id_vars="model_name", var_name="metric", value_name="value")

    # Create grouped bar chart
    fig = px.bar(
        plot_df,
        x="metric",
        y="value",
        color="model_name",
        barmode="group",
        title="Model Performance by Metric",
        labels={"value": "Score", "metric": "Metric"},
        color_discrete_sequence=px.colors.qualitative.Set2,
        height=400,
    )

    fig.update_layout(
        xaxis_title="Metric",
        yaxis_title="Score",
        yaxis=dict(range=[0, 1.1]),
        legend_title="Model",
        hovermode="x unified",
    )

    st.plotly_chart(fig, use_container_width=True)

    # Highlight best values table
    st.markdown("### Best Model by Metric")

    best_by_metric = {}
    for metric in metrics_to_plot:
        best_model = latest_metrics[metric].idxmax()
        best_value = latest_metrics[metric].max()
        best_by_metric[metric] = (best_model, best_value)

    # Create summary table
    summary_df = pd.DataFrame([
        {
            "Metric": metric.capitalize(),
            "Best Model": model,
            "Value": f"{value:.3f}"
        }
        for metric, (model, value) in best_by_metric.items()
    ])

    st.dataframe(summary_df, use_container_width=True, hide_index=True)


def _display_accuracy_timeline(performance_data: pd.DataFrame) -> None:
    """Display accuracy over time line chart."""
    st.markdown("### Accuracy Over Time")

    # Convert timestamp
    performance_data["timestamp"] = pd.to_datetime(performance_data["timestamp"])

    # Create line chart
    fig = px.line(
        performance_data,
        x="timestamp",
        y="accuracy",
        color="model_name",
        title="Model Accuracy Timeline",
        labels={"timestamp": "Time", "accuracy": "Accuracy"},
        markers=True,
        height=400,
    )

    fig.update_layout(
        xaxis_title="Time",
        yaxis_title="Accuracy",
        yaxis=dict(range=[0, 1.1]),
        legend_title="Model",
        hovermode="x unified",
    )

    # Add horizontal line for target
    fig.add_hline(
        y=0.66,
        line_dash="dash",
        line_color="green",
        annotation_text="Target: 66%",
        annotation_position="right"
    )

    st.plotly_chart(fig, use_container_width=True)


def _display_per_regime_performance(performance_data: pd.DataFrame) -> None:
    """Display per-regime performance breakdown."""
    st.markdown("### Performance by Market Regime")

    # Group by regime
    regime_perf = performance_data.groupby(["regime", "model_name"])["accuracy"].mean().reset_index()

    if regime_perf.empty:
        st.info("No regime-specific performance data available.")
        return

    # Create stacked bar chart
    fig = px.bar(
        regime_perf,
        x="regime",
        y="accuracy",
        color="model_name",
        title="Model Accuracy by Market Regime",
        labels={"regime": "Regime", "accuracy": "Accuracy"},
        barmode="group",
        height=350,
    )

    fig.update_layout(
        xaxis_title="Market Regime",
        yaxis_title="Accuracy",
        yaxis=dict(range=[0, 1.1]),
        legend_title="Model",
    )

    st.plotly_chart(fig, use_container_width=True)


def _display_feature_importance(
    feature_importance_table_path: str,
    hours_back: int,
) -> None:
    """Display feature importance heatmap."""
    st.markdown("### Feature Importance by Model")

    # Load feature importance data
    feature_data = _load_feature_importance(feature_importance_table_path, hours_back)

    if feature_data.empty:
        st.info("""
        **No feature importance data available.**

        Feature importance is extracted from XGBoost models when
        EnsemblePerformanceTracker.extract_feature_importance() is called.
        """)
        return

    # Pivot for heatmap
    top_features = (
        feature_data.groupby("feature_name")["importance"]
        .mean()
        .nlargest(20)
        .index
    )

    heatmap_data = feature_data[
        feature_data["feature_name"].isin(top_features)
    ].pivot(index="feature_name", columns="model_name", values="importance")

    if heatmap_data.empty:
        st.info("No feature importance data to display.")
        return

    # Create heatmap
    fig = px.imshow(
        heatmap_data.fillna(0),
        labels=dict(x="Model", y="Feature", color="Importance"),
        title="Top 20 Feature Importance by Model",
        color_continuous_scale="Viridis",
        aspect="auto",
        height=500,
    )

    fig.update_layout(
        xaxis_title="Model",
        yaxis_title="Feature",
    )

    st.plotly_chart(fig, use_container_width=True)


def _load_performance_data(table_path: str, hours_back: int) -> pd.DataFrame:
    """Load performance data from Delta Lake."""
    try:
        if not DeltaTable.is_deltatable(table_path):
            return pd.DataFrame()

        table = DeltaTable(table_path)
        df = table.to_pandas()

        if df.empty:
            return pd.DataFrame()

        # Filter by time
        cutoff_time = datetime.now() - pd.Timedelta(hours=hours_back)
        df["timestamp"] = pd.to_datetime(df["timestamp"])
        df = df[df["timestamp"] >= cutoff_time]

        return df

    except Exception as e:
        logger.error(f"Failed to load performance data: {e}")
        return pd.DataFrame()


def _load_feature_importance(table_path: str, hours_back: int) -> pd.DataFrame:
    """Load feature importance data from Delta Lake."""
    try:
        if not DeltaTable.is_deltatable(table_path):
            return pd.DataFrame()

        table = DeltaTable(table_path)
        df = table.to_pandas()

        if df.empty:
            return pd.DataFrame()

        # Filter by time
        cutoff_time = datetime.now() - pd.Timedelta(hours=hours_back)
        df["timestamp"] = pd.to_datetime(df["timestamp"])
        df = df[df["timestamp"] >= cutoff_time]

        return df

    except Exception as e:
        logger.error(f"Failed to load feature importance data: {e}")
        return pd.DataFrame()


def display_ensemble_weights(
    ensemble,
    current_regime: str = "neutral",
) -> None:
    """
    Display current ensemble weights by regime.

    Args:
        ensemble: VotingEnsemble instance
        current_regime: Current market regime
    """
    st.markdown("### Current Ensemble Weights")

    # Get weights for each regime
    from v6.ensemble.voting_ensemble import EnsembleConfig

    config = ensemble.config or EnsembleConfig()

    weights_df = pd.DataFrame({
        "Regime": ["Bull", "Bear", "Neutral"],
        "Model 1 Weight": config.bull_market_weights,
        "Model 2 Weight": config.bear_market_weights,
        "Model 3 Weight": config.neutral_weights,
    })

    # Highlight current regime
    def highlight_regime(row):
        if row["Regime"].lower() == current_regime.lower():
            return ["background-color: #90EE90"] * len(row)
        return [""] * len(row)

    styled_df = weights_df.style.apply(highlight_regime, axis=1)

    st.dataframe(styled_df, use_container_width=True, hide_index=True)

    st.caption(f"Current regime: **{current_regime.upper()}**")


def create_demo_data(
    n_samples: int = 100,
) -> None:
    """
    Create demo ensemble data for dashboard testing.

    This is a utility function for populating sample data
    when no real ensemble predictions have been run yet.

    Args:
        n_samples: Number of historical records to create
    """
    import random
    from datetime import timedelta

    # Sample models
    models = ["ensemble", "bull_market_model", "bear_market_model", "all_features_model"]
    regimes = ["bull", "bear", "neutral"]

    # Generate data
    data = []
    now = datetime.now()

    for i in range(n_samples):
        timestamp = now - timedelta(hours=i * 2)
        model = random.choice(models)
        regime = random.choice(regimes)

        # Generate realistic metrics
        base_acc = random.uniform(0.60, 0.68)

        if model == "ensemble":
            # Ensemble slightly better
            accuracy = base_acc + random.uniform(0.01, 0.03)
        else:
            accuracy = base_acc

        data.append({
            "timestamp": timestamp.strftime("%Y-%m-%d %H:%M:%S"),
            "model_name": model,
            "regime": regime,
            "accuracy": accuracy,
            "precision": accuracy - random.uniform(0.01, 0.03),
            "recall": accuracy - random.uniform(0.01, 0.03),
            "f1": accuracy - random.uniform(0.01, 0.02),
            "auc": accuracy + random.uniform(0.01, 0.02),
        })

    df = pd.DataFrame(data)

    # Write to Delta Lake
    from deltalake import write_deltalake

    write_deltalake("data/lake/ensemble_performance", df, mode="overwrite")

    logger.info(f"Created demo ensemble data: {len(df)} records")
