#!/bin/bash
# V3 Setup Script
# One-time setup for V3 Tasty Strategy Paper Trading System

echo "================================"
echo "V3 Tasty Strategy Setup"
echo "================================"
echo ""

# 1. Create directories
echo "1. Creating directories..."
mkdir -p v3/database/backups
mkdir -p v3/models
mkdir -p v3/logs
echo "   ✓ Directories created"
echo ""

# 2. Create database
echo "2. Creating database..."
if [ ! -f "v3/database/trading.db" ]; then
    cat v3/database/schema.sql | sqlite3 v3/database/trading.db
    echo "   ✓ Database created at v3/database/trading.db"
else
    echo "   ⚠ Database already exists, skipping"
fi
echo ""

# 3. Copy environment file
echo "3. Setting up environment variables..."
if [ ! -f "v3/.env" ]; then
    cp v3/.env.example v3/.env
    echo "   ✓ Created v3/.env from template"
    echo "   ⚠ Please edit v3/.env with your configuration"
else
    echo "   ⚠ v3/.env already exists, skipping"
fi
echo ""

# 4. Copy models from V2
echo "4. Copying models from V2..."
if [ -f "v2/wheel_binary_classifier_v2.pkl" ]; then
    cp v2/wheel_binary_classifier_v2.pkl v3/models/xgboost_binary.pkl
    echo "   ✓ Copied primary model to v3/models/xgboost_binary.pkl"
else
    echo "   ⚠ V2 model not found, please copy manually"
fi
echo ""

# 5. Verify Python dependencies
echo "5. Checking Python dependencies..."
python3 -c "import pandas; import numpy; import yaml; import sqlite3; import joblib" 2>/dev/null
if [ $? -eq 0 ]; then
    echo "   ✓ All required packages installed"
else
    echo "   ⚠ Some packages missing, install with:"
    echo "     pip install pandas numpy pyyaml joblib"
fi
echo ""

# 6. Test components
echo "6. Testing components..."
echo "   Testing model engine..."
python3 v3/src/model_engine.py
echo ""

echo "================================"
echo "Setup Complete!"
echo "================================"
echo ""
echo "Next steps:"
echo "1. Edit v3/config/config.yaml with your settings"
echo "2. Edit v3/.env with your environment variables"
echo "3. Run tests: python3 v3/src/model_engine.py"
echo "4. Install cron jobs (optional): crontab -e"
echo ""
echo "For more information, see v3/README.md"
