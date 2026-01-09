# Feature Analysis Dashboard - Complete Setup Guide

This document provides step-by-step instructions to recreate the Feature Analysis Dashboard application from scratch.

## Overview

The Feature Analysis Dashboard is a Flask-based web application that provides interactive visualization and analysis of financial market features for machine learning model development. It includes:

- **Feature Explorer**: Analyze features by datasource and symbol with discretized target rate plots
- **Feature Importance Ranking**: Use Random Forest to identify the most predictive features across all symbols
- **Feature Selection**: Interactive checkboxes to save selected features to a configuration file

## Prerequisites

- Python 3.8+
- SQLite database with the following schema:
  - `targets` table: `(date, symbol, target_event, target_high, target_low)`
  - `ask_indicators` view/table: `(date, symbol, [feature_columns])`
  - `bid_indicators` view/table: `(date, symbol, [feature_columns])`
  - `iv_indicators` view/table: `(date, symbol, [feature_columns])`
  - `trades_indicators` view/table: `(date, symbol, [feature_columns])`
  - `market_data` table: `(date, symbol, what_to_show, close, high, low, open)`

## Installation

### 1. Install Dependencies

```bash
pip install flask pandas numpy matplotlib scikit-learn
```

### 2. Create Directory Structure

```bash
mkdir -p dashboard/templates
```

### 3. Create Backend Application

Create `dashboard/app.py`:

```python
import os
import sqlite3
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from flask import Flask, render_template, request, jsonify
import io
import base64
from sklearn.ensemble import RandomForestClassifier

app = Flask(__name__)
DB_PATH = '/path/to/your/sentiment_data.db'  # UPDATE THIS PATH
TARGET_SYMBOL = 'QQQ'

def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/importance')
def importance():
    return render_template('importance.html')

@app.route('/api/symbols')
def get_symbols():
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT DISTINCT symbol FROM market_data ORDER BY symbol")
        symbols = [row['symbol'] for row in cursor.fetchall()]
        conn.close()
        symbols.insert(0, 'AGGREGATED')
        return jsonify(symbols)
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/sources')
def get_sources():
    sources = [
        {'id': 'ask_indicators', 'name': 'Ask Indicators'},
        {'id': 'bid_indicators', 'name': 'Bid Indicators'},
        {'id': 'iv_indicators', 'name': 'IV Indicators'},
        {'id': 'trades_indicators', 'name': 'Trades Indicators'},
        {'id': 'historical_volatility', 'name': 'Historical Volatility'}
    ]
    return jsonify(sources)

@app.route('/api/analyze')
def analyze():
    source = request.args.get('source')
    symbol = request.args.get('symbol')
    
    if not source or not symbol:
        return jsonify({'error': 'Missing source or symbol'}), 400

    try:
        conn = get_db_connection()
        
        # Load Targets
        targets_query = f"SELECT date, target_event FROM targets WHERE symbol = '{TARGET_SYMBOL}'"
        targets_df = pd.read_sql_query(targets_query, conn, parse_dates=['date'])
        targets_df = targets_df.sort_values('date').set_index('date')
        
        if targets_df.empty:
            return jsonify({'error': 'No targets found'}), 404
            
        global_target_rate = targets_df['target_event'].mean()

        # Load Feature Data
        if source == 'historical_volatility':
            query = "SELECT date, symbol, close, high, low, open FROM market_data WHERE what_to_show = 'HISTORICAL_VOLATILITY'"
        else:
            query = f"SELECT * FROM {source}"
            
        if symbol != 'AGGREGATED':
            if 'WHERE' in query:
                query += f" AND symbol = '{symbol}'"
            else:
                query += f" WHERE symbol = '{symbol}'"
            
        df = pd.read_sql_query(query, conn, parse_dates=['date'])
        conn.close()
        
        if df.empty:
            return jsonify({'error': f'No data found'}), 404

        # Aggregate
        numerical_cols = [col for col in df.columns if col not in ['date', 'symbol', 'what_to_show']]
        aggregated_df = df.groupby('date')[numerical_cols].mean().sort_index()

        # Align
        merged_df = pd.merge(aggregated_df, targets_df, left_index=True, right_index=True, how='inner')
        
        if len(merged_df) < 100:
             aligned_features = aggregated_df.reindex(targets_df.index, method='ffill')
             merged_df = pd.merge(aligned_features, targets_df, left_index=True, right_index=True, how='inner')

        if len(merged_df) < 50:
             return jsonify({'error': 'Not enough data'}), 404

        # Generate Plots
        plots = []
        for feature in numerical_cols:
            try:
                try:
                    merged_df['bin'] = pd.qcut(merged_df[feature], q=10, duplicates='drop')
                except:
                    merged_df['bin'] = pd.cut(merged_df[feature], bins=10)

                bin_stats = merged_df.groupby('bin', observed=False)['target_event'].mean()
                
                fig, ax = plt.subplots(figsize=(6, 4))
                bin_stats.plot(kind='bar', color='#3b82f6', alpha=0.8, ax=ax)
                ax.axhline(y=global_target_rate, color='#ef4444', linestyle='--', 
                          label=f'Global ({global_target_rate:.2f})')
                ax.set_title(f"{feature}", fontsize=10)
                ax.set_xlabel("")
                ax.set_ylabel("Target Rate")
                ax.tick_params(axis='x', rotation=45, labelsize=8)
                ax.legend(fontsize='small')
                plt.tight_layout()
                
                buf = io.BytesIO()
                plt.savefig(buf, format='png')
                plt.close(fig)
                buf.seek(0)
                img_base64 = base64.b64encode(buf.read()).decode('utf-8')
                
                plots.append({
                    'name': feature,
                    'image': f"data:image/png;base64,{img_base64}"
                })
            except Exception as e:
                print(f"Error plotting {feature}: {e}")
                continue
                
        return jsonify({'plots': plots})

    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/save_config', methods=['POST'])
def save_config():
    try:
        data = request.json
        config_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'feature_config.json')
        
        current_config = {}
        if os.path.exists(config_path):
            try:
                with open(config_path, 'r') as f:
                    import json
                    current_config = json.load(f)
            except:
                current_config = {'selected_features': []}
        
        if 'selected_features' not in current_config:
            current_config['selected_features'] = []
            
        source = data.get('source')
        selected_names = set(data.get('selected', []))
        
        if not source:
            return jsonify({'error': 'Source is required'}), 400
            
        new_list = [f for f in current_config.get('selected_features', []) 
                   if f.get('source') != source]
        
        for name in selected_names:
            new_list.append({'name': name, 'source': source})
            
        current_config['selected_features'] = new_list
        
        import json
        with open(config_path, 'w') as f:
            json.dump(current_config, f, indent=4)
            
        return jsonify({'status': 'success', 'count': len(new_list)})

    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/load_config')
def load_config():
    try:
        config_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'feature_config.json')
        if os.path.exists(config_path):
            import json
            with open(config_path, 'r') as f:
                return jsonify(json.load(f))
        return jsonify({'selected_features': []})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/feature_importance')
def feature_importance():
    try:
        conn = get_db_connection()
        
        # Load Targets
        targets_query = f"SELECT date, target_event FROM targets WHERE symbol = '{TARGET_SYMBOL}'"
        targets_df = pd.read_sql_query(targets_query, conn, parse_dates=['date'])
        targets_df = targets_df.sort_values('date').set_index('date')
        global_target_rate = targets_df['target_event'].mean()
        
        if targets_df.empty:
            return jsonify({'error': 'No targets found'}), 404

        # Load ALL Sources and Symbols
        sources = [
            {'id': 'ask_indicators', 'query': "SELECT * FROM ask_indicators"},
            {'id': 'bid_indicators', 'query': "SELECT * FROM bid_indicators"},
            {'id': 'iv_indicators', 'query': "SELECT * FROM iv_indicators"},
            {'id': 'trades_indicators', 'query': "SELECT * FROM trades_indicators"},
            {'id': 'historical_volatility', 'query': "SELECT date, symbol, close, high, low, open FROM market_data WHERE what_to_show = 'HISTORICAL_VOLATILITY'"}
        ]
        
        combined_features = pd.DataFrame(index=targets_df.index)
        feature_source_map = {}

        for source in sources:
            df = pd.read_sql_query(source['query'], conn, parse_dates=['date'])
            if df.empty: continue
            
            symbols = df['symbol'].unique() if 'symbol' in df.columns else ['UNKNOWN']
            
            for symbol in symbols:
                symbol_df = df[df['symbol'] == symbol] if 'symbol' in df.columns else df
                num_cols = [col for col in symbol_df.columns 
                           if col not in ['date', 'symbol', 'what_to_show']]
                
                if len(num_cols) == 0:
                    continue
                    
                agg_df = symbol_df.groupby('date')[num_cols].mean().sort_index()
                aligned = agg_df.reindex(targets_df.index, method='ffill')
                
                prefix = f"{source['id']}__{symbol}__"
                aligned = aligned.add_prefix(prefix)
                
                for col in num_cols:
                    feature_source_map[prefix + col] = {
                        'name': col, 
                        'source': source['id'],
                        'symbol': symbol
                    }
                
                combined_features = pd.merge(combined_features, aligned, 
                                            left_index=True, right_index=True, how='left')

        conn.close()
        
        # Prepare for Random Forest
        combined_features = combined_features.fillna(method='bfill').fillna(0)
        X = combined_features
        y = targets_df['target_event']
        
        common_idx = X.index.intersection(y.index)
        X = X.loc[common_idx]
        y = y.loc[common_idx]
        
        if len(X) < 100:
             return jsonify({'error': 'Not enough data'}), 400

        # Train Random Forest
        rf = RandomForestClassifier(n_estimators=100, max_depth=10, random_state=42, n_jobs=-1)
        rf.fit(X, y)
        
        importances = rf.feature_importances_
        indices = np.argsort(importances)[::-1]
        
        top_n = 50
        top_indices = indices[:top_n]
        
        results = []
        
        for idx in top_indices:
            full_name = X.columns[idx]
            importance_score = importances[idx]
            meta = feature_source_map.get(full_name, 
                                         {'name': full_name, 'source': 'unknown', 'symbol': 'UNKNOWN'})
            
            feature_data = X[full_name]
            
            try:
                plot_df = pd.DataFrame({'feature': feature_data, 'target': y})
                
                try:
                    plot_df['bin'] = pd.qcut(plot_df['feature'], q=10, duplicates='drop')
                except:
                    plot_df['bin'] = pd.cut(plot_df['feature'], bins=10)
                    
                bin_stats = plot_df.groupby('bin', observed=False)['target'].mean()
                
                fig, ax = plt.subplots(figsize=(6, 4))
                bin_stats.plot(kind='bar', color='#10b981', alpha=0.8, ax=ax)
                ax.axhline(y=global_target_rate, color='#ef4444', linestyle='--', 
                          label=f'Global ({global_target_rate:.2f})')
                
                ax.set_title(f"{meta['name']} - {meta['symbol']}\\n(Imp: {importance_score:.4f})", 
                           fontsize=10)
                ax.set_xlabel("")
                ax.set_ylabel("Target Rate")
                ax.tick_params(axis='x', rotation=45, labelsize=8)
                plt.tight_layout()
                
                buf = io.BytesIO()
                plt.savefig(buf, format='png')
                plt.close(fig)
                buf.seek(0)
                img_base64 = base64.b64encode(buf.read()).decode('utf-8')
                
                results.append({
                    'rank': int(len(results) + 1),
                    'name': meta['name'],
                    'source': meta['source'],
                    'symbol': meta['symbol'],
                    'importance': float(importance_score),
                    'image': f"data:image/png;base64,{img_base64}"
                })
                
            except Exception as e:
                print(f"Error plotting {full_name}: {e}")
                
        return jsonify({'features': results})

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

if __name__ == '__main__':
    app.run(debug=False, port=5000)
```

### 4. Create Frontend Templates

Create `dashboard/templates/index.html`:

```html
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Feature Analysis Dashboard</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <style>
        body { background-color: #0f172a; color: #e2e8f0; }
        .plot-card { background-color: #1e293b; border-radius: 0.5rem; padding: 1rem; }
        select, button { background-color: #334155; border: 1px solid #475569; color: white; }
    </style>
</head>
<body class="p-6">
    <div class="max-w-7xl mx-auto">
        <header class="mb-8 flex justify-between items-center">
            <h1 class="text-3xl font-bold text-blue-400">Feature Analysis Dashboard</h1>
            <div class="flex gap-4 items-center">
                <a href="/importance" class="text-green-400 hover:text-green-300 font-semibold mr-4">
                    ✨ View Feature Importance
                </a>
                <select id="sourceSelect" class="p-2 rounded">
                    <option value="" disabled selected>Select Datasource</option>
                </select>
                <select id="symbolSelect" class="p-2 rounded">
                    <option value="" disabled selected>Select Symbol</option>
                </select>
                <button onclick="runAnalysis()" class="px-4 py-2 bg-blue-600 hover:bg-blue-700 rounded font-semibold">
                    Run Analysis
                </button>
            </div>
        </header>
        
        <div id="controls" class="hidden mb-6 flex justify-between items-center bg-slate-800 p-4 rounded">
            <div class="flex gap-4">
                <button onclick="toggleAll(true)" class="px-3 py-1 bg-slate-600 hover:bg-slate-500 rounded text-sm">Select All</button>
                <button onclick="toggleAll(false)" class="px-3 py-1 bg-slate-600 hover:bg-slate-500 rounded text-sm">Deselect All</button>
            </div>
            <button onclick="saveSelection()" class="px-4 py-2 bg-green-600 hover:bg-green-700 rounded font-semibold flex items-center gap-2">
                <span>Save Feature Selection</span>
                <span id="saveStatus" class="text-xs font-normal hidden">Saved!</span>
            </button>
        </div>

        <div id="loading" class="hidden text-center py-12">
            <div class="animate-spin rounded-full h-12 w-12 border-b-2 border-blue-500 mx-auto"></div>
            <p class="mt-4 text-gray-400">Generating plots...</p>
        </div>

        <div id="error" class="hidden bg-red-900/50 border border-red-500 text-red-200 p-4 rounded mb-6"></div>

        <div id="plotsGrid" class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6"></div>
    </div>

    <script>
        let currentConfig = { selected_features: [] };

        async function loadOptions() {
            try {
                const [sourcesRes, symbolsRes, configRes] = await Promise.all([
                    fetch('/api/sources'),
                    fetch('/api/symbols'),
                    fetch('/api/load_config')
                ]);
                
                const sources = await sourcesRes.json();
                const symbols = await symbolsRes.json();
                currentConfig = await configRes.json();
                
                const sourceSelect = document.getElementById('sourceSelect');
                sources.forEach(s => {
                    const opt = document.createElement('option');
                    opt.value = s.id;
                    opt.text = s.name;
                    sourceSelect.appendChild(opt);
                });

                const symbolSelect = document.getElementById('symbolSelect');
                symbols.forEach(s => {
                    const opt = document.createElement('option');
                    opt.value = s;
                    opt.text = s;
                    symbolSelect.appendChild(opt);
                });
                
                sourceSelect.value = 'ask_indicators';
                symbolSelect.value = 'AGGREGATED';

            } catch (e) {
                console.error("Failed to load options", e);
            }
        }

        async function runAnalysis() {
            const source = document.getElementById('sourceSelect').value;
            const symbol = document.getElementById('symbolSelect').value;
            
            if (!source || !symbol) return;

            const grid = document.getElementById('plotsGrid');
            const loading = document.getElementById('loading');
            const errorDiv = document.getElementById('error');
            const controls = document.getElementById('controls');
            
            grid.innerHTML = '';
            errorDiv.classList.add('hidden');
            controls.classList.add('hidden');
            loading.classList.remove('hidden');

            try {
                const res = await fetch(\`/api/analyze?source=\${source}&symbol=\${symbol}\`);
                const data = await res.json();

                if (!res.ok) {
                    throw new Error(data.error || 'Analysis failed');
                }

                data.plots.forEach(plot => {
                    const isSelected = currentConfig.selected_features.some(f => f.name === plot.name && f.source === source);
                    
                    const card = document.createElement('div');
                    card.className = 'plot-card relative';
                    card.innerHTML = \`
                        <div class="flex justify-between items-start mb-2">
                            <h3 class="text-lg font-semibold text-gray-200">\${plot.name}</h3>
                            <label class="flex items-center gap-2 cursor-pointer bg-slate-700 px-2 py-1 rounded hover:bg-slate-600">
                                <input type="checkbox" class="feature-checkbox w-4 h-4 text-blue-600 rounded" 
                                    value="\${plot.name}" \${isSelected ? 'checked' : ''}>
                                <span class="text-sm">Include</span>
                            </label>
                        </div>
                        <img src="\${plot.image}" class="w-full rounded" alt="\${plot.name}">
                    \`;
                    grid.appendChild(card);
                });
                
                controls.classList.remove('hidden');

            } catch (e) {
                errorDiv.textContent = e.message;
                errorDiv.classList.remove('hidden');
            } finally {
                loading.classList.add('hidden');
            }
        }
        
        function toggleAll(checked) {
            document.querySelectorAll('.feature-checkbox').forEach(cb => cb.checked = checked);
        }
        
        async function saveSelection() {
            const source = document.getElementById('sourceSelect').value;
            const checkboxes = document.querySelectorAll('.feature-checkbox:checked');
            const selected = Array.from(checkboxes).map(cb => cb.value);
            
            const saveStatus = document.getElementById('saveStatus');
            
            try {
                const res = await fetch('/api/save_config', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ source, selected })
                });
                
                if (res.ok) {
                    currentConfig.selected_features = currentConfig.selected_features.filter(f => f.source !== source);
                    selected.forEach(name => {
                        currentConfig.selected_features.push({ name, source });
                    });
                    
                    saveStatus.classList.remove('hidden');
                    setTimeout(() => saveStatus.classList.add('hidden'), 2000);
                } else {
                    alert('Failed to save selection');
                }
            } catch (e) {
                console.error(e);
                alert('Error saving selection');
            }
        }

        loadOptions();
    </script>
</body>
</html>
```

Create `dashboard/templates/importance.html`:

```html
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Feature Importance - Analysis Dashboard</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <style>
        body { background-color: #0f172a; color: #e2e8f0; }
        .plot-card { background-color: #1e293b; border-radius: 0.5rem; padding: 1rem; }
        select, button { background-color: #334155; border: 1px solid #475569; color: white; }
    </style>
</head>
<body class="p-6">
    <div class="max-w-7xl mx-auto">
        <header class="mb-8 flex justify-between items-center">
            <div>
                <h1 class="text-3xl font-bold text-green-400">Feature Importance Ranking</h1>
                <a href="/" class="text-blue-400 hover:underline text-sm">← Back to Explorer</a>
            </div>
            <div class="flex gap-4 items-center">
                <button onclick="calculateImportance()" class="px-4 py-2 bg-green-600 hover:bg-green-700 rounded font-semibold">
                    Calculate Importance
                </button>
            </div>
        </header>

        <div id="controls" class="hidden mb-6 flex justify-between items-center bg-slate-800 p-4 rounded">
            <div class="flex gap-4">
                <button onclick="toggleAll(true)" class="px-3 py-1 bg-slate-600 hover:bg-slate-500 rounded text-sm">Select All</button>
                <button onclick="toggleAll(false)" class="px-3 py-1 bg-slate-600 hover:bg-slate-500 rounded text-sm">Deselect All</button>
            </div>
            <button onclick="saveSelection()" class="px-4 py-2 bg-blue-600 hover:bg-blue-700 rounded font-semibold flex items-center gap-2">
                <span>Save Selected Features</span>
                <span id="saveStatus" class="text-xs font-normal hidden">Saved!</span>
            </button>
        </div>

        <div id="loading" class="hidden text-center py-12">
            <div class="animate-spin rounded-full h-12 w-12 border-b-2 border-green-500 mx-auto"></div>
            <p class="mt-4 text-gray-400">Training Random Forest & Ranking Features...<br>This may take a minute.</p>
        </div>

        <div id="error" class="hidden bg-red-900/50 border border-red-500 text-red-200 p-4 rounded mb-6"></div>

        <div id="plotsGrid" class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6"></div>
    </div>

    <script>
        let currentConfig = { selected_features: [] };

        async function loadConfig() {
            try {
                const res = await fetch('/api/load_config');
                currentConfig = await res.json();
            } catch (e) {
                console.error("Failed to load config", e);
            }
        }

        async function calculateImportance() {
            const grid = document.getElementById('plotsGrid');
            const loading = document.getElementById('loading');
            const errorDiv = document.getElementById('error');
            const controls = document.getElementById('controls');
            
            grid.innerHTML = '';
            errorDiv.classList.add('hidden');
            controls.classList.add('hidden');
            loading.classList.remove('hidden');

            try {
                if (!currentConfig.selected_features) {
                     await loadConfig();
                }

                const res = await fetch('/api/feature_importance');
                const data = await res.json();

                if (!res.ok) {
                    throw new Error(data.error || 'Calculation failed');
                }

                data.features.forEach(feat => {
                    const isSelected = currentConfig.selected_features.some(f => f.name === feat.name && f.source === feat.source);
                    
                    const card = document.createElement('div');
                    card.className = 'plot-card relative border border-slate-700';
                    card.innerHTML = \`
                        <div class="flex justify-between items-start mb-2">
                            <div>
                                <span class="text-xs font-bold text-green-400">#\${feat.rank}</span>
                                <span class="text-xs text-slate-400 ml-1">Imp: \${feat.importance.toFixed(4)}</span>
                                <h3 class="text-lg font-semibold text-gray-200">\${feat.name}</h3>
                                <div class="text-xs text-slate-500 uppercase tracking-wider">\${feat.source}</div>
                                <div class="text-xs font-bold text-blue-400 mt-1">\${feat.symbol}</div>
                            </div>
                            <label class="flex items-center gap-2 cursor-pointer bg-slate-700 px-2 py-1 rounded hover:bg-slate-600">
                                <input type="checkbox" class="feature-checkbox w-4 h-4 text-green-500 rounded" 
                                    data-name="\${feat.name}" data-source="\${feat.source}" \${isSelected ? 'checked' : ''}>
                                <span class="text-sm">Include</span>
                            </label>
                        </div>
                        <img src="\${feat.image}" class="w-full rounded" alt="\${feat.name}">
                    \`;
                    grid.appendChild(card);
                });
                
                controls.classList.remove('hidden');

            } catch (e) {
                errorDiv.textContent = e.message;
                errorDiv.classList.remove('hidden');
            } finally {
                loading.classList.add('hidden');
            }
        }
        
        function toggleAll(checked) {
            document.querySelectorAll('.feature-checkbox').forEach(cb => cb.checked = checked);
        }
        
        async function saveSelection() {
            const checkboxes = document.querySelectorAll('.feature-checkbox:checked');
            const saveStatus = document.getElementById('saveStatus');
            
            const selectionsBySource = {};
            
            checkboxes.forEach(cb => {
                const source = cb.dataset.source;
                const name = cb.dataset.name;
                
                if (!selectionsBySource[source]) {
                    selectionsBySource[source] = [];
                }
                selectionsBySource[source].push(name);
            });
            
            try {
                for (const [source, selected] of Object.entries(selectionsBySource)) {
                    await fetch('/api/save_config', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ source, selected })
                    });
                }
                
                await loadConfig();
                
                saveStatus.classList.remove('hidden');
                setTimeout(() => saveStatus.classList.add('hidden'), 2000);
            } catch (e) {
                console.error(e);
                alert('Error saving selection');
            }
        }
        
        loadConfig();
    </script>
</body>
</html>
```

## Running the Application

### 1. Update Configuration

Edit `dashboard/app.py` and update:
- `DB_PATH`: Path to your SQLite database
- `TARGET_SYMBOL`: The symbol used for target events (default: 'QQQ')

### 2. Start the Server

```bash
cd /path/to/your/project
python3 dashboard/app.py
```

### 3. Access the Dashboard

Open your browser and navigate to:
- Main Dashboard: `http://127.0.0.1:5000`
- Feature Importance: `http://127.0.0.1:5000/importance`

## Usage Guide

### Feature Explorer

1. Select a **Datasource** (Ask, Bid, IV, Trades, or Historical Volatility)
2. Select a **Symbol** (specific ticker or AGGREGATED for market-wide average)
3. Click **Run Analysis**
4. Review the discretized plots showing target event rate per feature bin
5. Check the boxes for features you want to include
6. Click **Save Feature Selection** to save to `feature_config.json`

### Feature Importance Ranking

1. Click **✨ View Feature Importance** in the header
2. Click **Calculate Importance**
3. Wait for Random Forest training (may take 1-2 minutes)
4. Review the top 50 features ranked by importance
5. Each card shows:
   - Rank and importance score
   - Feature name
   - Data source
   - Symbol name
   - Discretized plot
6. Select features and click **Save Selected Features**

## Output

The application generates:
- `feature_config.json`: Contains selected features organized by source

## Troubleshooting

### Database Connection Issues
- Verify `DB_PATH` is correct
- Ensure database has required tables/views
- Check database permissions

### No Data Returned
- Verify target data exists for `TARGET_SYMBOL`
- Check that indicator views contain data
- Ensure date ranges overlap between features and targets

### Slow Performance
- Reduce number of symbols in database
- Limit date range in queries
- Reduce Random Forest `n_estimators` parameter

## Architecture Notes

### Data Flow
1. User selects datasource and symbol
2. Backend loads targets for QQQ
3. Backend loads features from selected source
4. Features are aggregated (if AGGREGATED) and aligned to target timeline
5. Features are discretized into bins
6. Target event rate is calculated per bin
7. Plots are generated and encoded as base64
8. Frontend displays plots with checkboxes

### Feature Importance Algorithm
1. Load all features from all sources and symbols
2. Prefix each feature with `source__symbol__` for uniqueness
3. Align all features to target timeline using forward-fill
4. Train Random Forest classifier
5. Extract feature importances
6. Select top 50 features
7. Generate plots for each top feature
8. Return ranked results with symbol information

## Customization

### Change Number of Top Features
In `app.py`, modify:
```python
top_n = 50  # Change to desired number
```

### Adjust Plot Bins
In `app.py`, modify:
```python
pd.qcut(merged_df[feature], q=10, duplicates='drop')  # Change q=10 to desired bins
```

### Modify Random Forest Parameters
In `app.py`, modify:
```python
rf = RandomForestClassifier(n_estimators=100, max_depth=10, random_state=42, n_jobs=-1)
```

### Change Color Scheme
Edit the `<style>` sections in HTML templates to customize colors.

## License

This application is provided as-is for internal use.
