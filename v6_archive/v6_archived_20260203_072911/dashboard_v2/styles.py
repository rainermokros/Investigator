import streamlit as st

def apply_custom_styles():
    """Apply premium custom CSS to the Streamlit app."""
    st.markdown("""
        <style>
        /* Main App Background */
        .stApp {
            background: linear-gradient(135deg, #0f172a 0%, #1e293b 100%);
            color: #f8fafc;
        }

        /* Glassmorphism Card Effect */
        .premium-card {
            background: rgba(30, 41, 59, 0.7);
            backdrop-filter: blur(10px);
            border-radius: 16px;
            padding: 24px;
            border: 1px solid rgba(255, 255, 255, 0.1);
            margin-bottom: 20px;
            box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.1), 0 2px 4px -1px rgba(0, 0, 0, 0.06);
        }

        /* Portfolio Banner */
        .portfolio-banner {
            background: linear-gradient(90deg, #3b82f6 0%, #2dd4bf 100%);
            border-radius: 20px;
            padding: 30px;
            margin-bottom: 40px;
            color: white;
            box-shadow: 0 10px 15px -3px rgba(59, 130, 246, 0.3);
        }

        /* Custom Metric Styles */
        div[data-testid="stMetric"] {
            background: rgba(255, 255, 255, 0.05);
            padding: 15px;
            border-radius: 12px;
            border-left: 4px solid #3b82f6;
        }

        /* Strategy Item (Expandable-like styling) */
        .strategy-item {
            background: rgba(30, 41, 59, 0.5);
            border-radius: 12px;
            margin-bottom: 12px;
            padding: 16px;
            border: 1px solid rgba(255, 255, 255, 0.05);
            transition: all 0.3s ease;
        }
        .strategy-item:hover {
            border-color: rgba(59, 130, 246, 0.5);
            background: rgba(30, 41, 59, 0.8);
        }

        /* Data Tables */
        .table-premium {
            width: 100%;
            border-collapse: collapse;
            font-size: 0.9rem;
        }
        .table-premium th {
            text-align: left;
            color: #94a3b8;
            padding: 12px;
            border-bottom: 2px solid rgba(255, 255, 255, 0.1);
        }
        .table-premium td {
            padding: 12px;
            border-bottom: 1px solid rgba(255, 255, 255, 0.05);
        }

        /* Status Badges */
        .badge {
            padding: 4px 10px;
            border-radius: 20px;
            font-size: 0.75rem;
            font-weight: 600;
        }
        .badge-positive { background: rgba(34, 197, 94, 0.2); color: #4ade80; }
        .badge-negative { background: rgba(239, 68, 68, 0.2); color: #f87171; }
        .badge-neutral { background: rgba(148, 163, 184, 0.2); color: #cbd5e1; }
        
        /* Sidebar styling */
        [data-testid="stSidebar"] {
            background-color: #0f172a;
            border-right: 1px solid rgba(255, 255, 255, 0.1);
        }
        </style>
    """, unsafe_allow_html=True)
