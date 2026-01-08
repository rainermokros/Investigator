import numpy as np
import tensorflow as tf
from tensorflow.keras.layers import (
    Input,
    Conv1D,
    Dense,
    concatenate,
    Embedding,
    GlobalAveragePooling1D,
    Flatten,
    Dropout,
    BatchNormalization,
    MultiHeadAttention,
    LayerNormalization,
    Add,
    MaxPooling1D,
    Lambda,
    Reshape,
)
from tensorflow.keras.models import Model
from tensorflow.keras.regularizers import l2
import keras_tuner as kt


def residual_cnn_block(x, filters, kernel_size, dropout_rate=0.3, l2_reg=1e-4):
    """Residual CNN block with batch normalization"""
    # First conv layer
    conv1 = Conv1D(filters=filters, kernel_size=kernel_size, padding='same', 
                   kernel_regularizer=l2(l2_reg))(x)
    bn1 = BatchNormalization()(conv1)
    act1 = tf.keras.activations.relu(bn1)
    drop1 = Dropout(dropout_rate)(act1)
    
    # Second conv layer
    conv2 = Conv1D(filters=filters, kernel_size=kernel_size, padding='same',
                   kernel_regularizer=l2(l2_reg))(drop1)
    bn2 = BatchNormalization()(conv2)
    
    # Residual connection (match dimensions if needed)
    if x.shape[-1] != filters:
        x = Conv1D(filters=filters, kernel_size=1, padding='same')(x)
    
    # Add residual
    added = Add()([x, bn2])
    activated = tf.keras.activations.relu(added)
    
    return activated


def create_branch_network(input_layer, name_prefix, hp):
    """Create a specialized branch for each data type (ask, bid, iv, trades)"""
    
    # Hyperparameters for this branch
    n_blocks = hp.Int(f'{name_prefix}_n_blocks', min_value=2, max_value=12, default=3)
    initial_filters = hp.Int(f'{name_prefix}_initial_filters', min_value=32, max_value=96, step=8, default=48)
    kernel_size = hp.Choice(f'{name_prefix}_kernel_size', values=[5, 7, 9], default=7)
    dropout_rate = hp.Float(f'{name_prefix}_dropout', min_value=0.2, max_value=0.5, step=0.1, default=0.3)
    
    x = input_layer
    
    # Stack of residual CNN blocks with increasing filters
    for i in range(n_blocks):
        filters = initial_filters * (2 ** min(i, 2))  # Double filters up to 3x
        x = residual_cnn_block(x, filters, kernel_size, dropout_rate)
        
        # Add pooling after every 2 blocks to reduce temporal dimension
        if (i + 1) % 2 == 0 and i < n_blocks - 1:
            x = MaxPooling1D(pool_size=2)(x)
    
    # Multi-head attention for temporal dependencies
    n_heads = hp.Choice(f'{name_prefix}_n_heads', values=[2, 4, 6], default=4)
    attention_output = MultiHeadAttention(
        num_heads=n_heads, 
        key_dim=x.shape[-1] // n_heads,
        dropout=dropout_rate
    )(x, x)
    
    # Add & Norm
    x = Add()([x, attention_output])
    x = LayerNormalization()(x)
    
    # Global pooling
    pooled = GlobalAveragePooling1D()(x)
    
    # Dense layers for further feature extraction
    dense_units = hp.Int('branch_dense_units', min_value=128, max_value=384, step=64, default=32)
    dense = Dense(dense_units, activation='relu', kernel_regularizer=l2(1e-4))(pooled)
    dense = Dropout(dropout_rate)(dense)
    dense = BatchNormalization()(dense)
    
    return dense


def build_model(hp, numeric_shapes, n_categorical_features):
    """
    Multi-branch architecture for parallel processing of different data types
    
    Args:
        hp: Keras Tuner hyperparameters
        numeric_shapes: Dict with shapes for each input type
        n_categorical_features: Number of unique categorical values
    """
    
    # ============== INPUT LAYERS ==============
    ask_input = Input(shape=numeric_shapes['ask'], name="ask_input")
    bid_input = Input(shape=numeric_shapes['bid'], name="bid_input")
    iv_input = Input(shape=numeric_shapes['iv'], name="iv_input")
    trades_input = Input(shape=numeric_shapes['trades'], name="trades_input")
    categorical_input = Input(shape=(1,), name="categorical_input")
    
    # ============== PARALLEL BRANCHES ==============
    # Each branch specializes in one data type
    ask_branch = create_branch_network(ask_input, 'ask', hp)
    bid_branch = create_branch_network(bid_input, 'bid', hp)
    iv_branch = create_branch_network(iv_input, 'iv', hp)
    trades_branch = create_branch_network(trades_input, 'trades', hp)
    
    # ============== CATEGORICAL EMBEDDING ==============
    embedding_dim = hp.Int('embedding_dim', min_value=5, max_value=30, step=5, default=20)
    embedding_layer = Embedding(
        input_dim=n_categorical_features, 
        output_dim=embedding_dim,
        embeddings_regularizer=l2(1e-5),
        name="symbol_embedding"
    )(categorical_input)
    embedding_output = Flatten()(embedding_layer)
    
    # ============== CROSS-BRANCH ATTENTION ==============
    # Stack branch outputs for cross-attention
    # Shape: (batch, 4, features) where 4 is number of branches
    branch_features = ask_branch.shape[-1]
    
    # Ensure all branches have same dimension
    reshaper = Reshape((1, -1))
    ask_reshaped = reshaper(ask_branch)
    bid_reshaped = reshaper(bid_branch)
    iv_reshaped = reshaper(iv_branch)
    trades_reshaped = reshaper(trades_branch)
    
    stacked_branches = concatenate([ask_reshaped, bid_reshaped, iv_reshaped, trades_reshaped], axis=1)
    
    # Multi-head attention across branches
    cross_attention_heads = hp.Choice('cross_attention_heads', values=[2, 3, 4], default=3)
    cross_attention = MultiHeadAttention(
        num_heads=cross_attention_heads,
        key_dim=branch_features // cross_attention_heads,
        dropout=0.2
    )(stacked_branches, stacked_branches)
    
    cross_attention = Add()([stacked_branches, cross_attention])
    cross_attention = LayerNormalization()(cross_attention)
    cross_attention_flat = Flatten()(cross_attention)
    
    # ============== FUSION LAYER ==============
    # Combine all features
    fusion_type = hp.Choice('fusion_type', values=['concat', 'attention_weighted'], default='concat')
    
    if fusion_type == 'concat':
        # Simple concatenation
        fused = concatenate([
            ask_branch, bid_branch, iv_branch, trades_branch, 
            embedding_output, cross_attention_flat
        ])
    else:
        # Attention-weighted fusion
        all_branches = concatenate([ask_branch, bid_branch, iv_branch, trades_branch])
        fused = concatenate([all_branches, embedding_output, cross_attention_flat])
    
    # ============== SHARED DEEP LAYERS ==============
    n_fusion_layers = hp.Int('n_fusion_layers', min_value=2, max_value=4, default=3)
    fusion_units = hp.Int('fusion_units', min_value=64, max_value=384, step=32, default=256)
    fusion_dropout = hp.Float('fusion_dropout', min_value=0.3, max_value=0.6, step=0.1, default=0.4)
    
    x = fused
    for i in range(n_fusion_layers):
        units = fusion_units // (2 ** i)  # Gradually reduce units
        x = Dense(units, activation='relu', kernel_regularizer=l2(1e-4))(x)
        x = Dropout(fusion_dropout)(x)
        x = BatchNormalization()(x)
    
    # ============== OUTPUT HEADS ==============
    # Separate heads for each target with specialized layers
    
    # Regression output 1 (e.g., price prediction)
    reg1_hidden = Dense(64, activation='relu', kernel_regularizer=l2(1e-4))(x)
    reg1_hidden = Dropout(0.3)(reg1_hidden)
    regression_output_1 = Dense(1, name="regression_output_1")(reg1_hidden)
    
    # Regression output 2 (e.g., volatility prediction)
    reg2_hidden = Dense(64, activation='relu', kernel_regularizer=l2(1e-4))(x)
    reg2_hidden = Dropout(0.3)(reg2_hidden)
    regression_output_2 = Dense(1, name="regression_output_2")(reg2_hidden)
    
    # Classification output (e.g., direction or regime)
    class_hidden = Dense(64, activation='relu', kernel_regularizer=l2(1e-4))(x)
    class_hidden = Dropout(0.3)(class_hidden)
    classification_output = Dense(1, activation="sigmoid", name="classification_output")(class_hidden)
    
    # ============== BUILD MODEL ==============
    model = Model(
        inputs=[ask_input, bid_input, iv_input, trades_input, categorical_input],
        outputs=[regression_output_1, regression_output_2, classification_output],
    )
    
    # ============== COMPILE ==============
    learning_rate = hp.Choice('learning_rate', values=[5e-3, 1e-3, 5e-4], default=1e-3)
    
    model.compile(
        optimizer=tf.keras.optimizers.Adam(learning_rate=learning_rate, clipnorm=1.0),
        loss={
            "regression_output_1": "mse",
            "regression_output_2": "mse", 
            "classification_output": "binary_crossentropy",
        },
        loss_weights={
            "regression_output_1": hp.Float('reg1_weight', 0.5, 2.0, default=0.6),
            "regression_output_2": hp.Float('reg2_weight', 0.5, 2.0, default=1.6),
            "classification_output": hp.Float('class_weight', 0.5, 2.0, default=0.6),
        },
        metrics={
            "regression_output_1": ["mae", "mse"],
            "regression_output_2": ["mae", "mse"],
            "classification_output": ["accuracy", tf.keras.metrics.AUC(name='auc')],
        },
    )
    
    return model


def main():
    files = [
        "processed_with_embedding_ask.npz",
        "processed_with_embedding_bid.npz",
        "processed_with_embedding_iv.npz",
        "processed_with_embedding_trades.npz",
    ]
    
    print("Loading data files...")
    loaded_data = {}
    for file in files:
        data_type = file.split('_')[-1].replace('.npz', '')  # Extract 'ask', 'bid', etc.
        loaded_data[data_type] = np.load(file, allow_pickle=True)

    # Find minimum number of samples to ensure data alignment
    train_counts = [d['X_train_numeric'].shape[0] for d in loaded_data.values()]
    train_counts.append(loaded_data['ask']['X_train_categorical'].shape[0])
    train_counts.append(loaded_data['ask']['y_train'].shape[0])
    
    val_counts = [d['X_val_numeric'].shape[0] for d in loaded_data.values()]
    val_counts.append(loaded_data['ask']['X_val_categorical'].shape[0])
    val_counts.append(loaded_data['ask']['y_val'].shape[0])

    test_counts = [d['X_test_numeric'].shape[0] for d in loaded_data.values()]
    test_counts.append(loaded_data['ask']['X_test_categorical'].shape[0])
    test_counts.append(loaded_data['ask']['y_test'].shape[0])

    min_train_samples = min(train_counts)
    min_val_samples = min(val_counts)
    min_test_samples = min(test_counts)
    
    # Determine max features for padding
    max_features = {}
    for data_type in ['ask', 'bid', 'iv', 'trades']:
        max_features[data_type] = loaded_data[data_type]['X_train_numeric'].shape[2]
    
    # Prepare data dictionaries
    X_train = {}
    X_val = {}
    X_test = {}
    
    for data_type in ['ask', 'bid', 'iv', 'trades']:
        X_train[f'{data_type}_input'] = loaded_data[data_type]['X_train_numeric'][:min_train_samples].astype(np.float32)
        X_val[f'{data_type}_input'] = loaded_data[data_type]['X_val_numeric'][:min_val_samples].astype(np.float32)
        X_test[f'{data_type}_input'] = loaded_data[data_type]['X_test_numeric'][:min_test_samples].astype(np.float32)
    
    # Use categorical from first file (should be same across all)
    X_train['categorical_input'] = loaded_data['ask']['X_train_categorical'][:min_train_samples].astype(np.int32)
    X_val['categorical_input'] = loaded_data['ask']['X_val_categorical'][:min_val_samples].astype(np.int32)
    X_test['categorical_input'] = loaded_data['ask']['X_test_categorical'][:min_test_samples].astype(np.int32)
    
    # Targets (same across all files)
    y_train = loaded_data['ask']['y_train'][:min_train_samples].astype(np.float32)
    y_val = loaded_data['ask']['y_val'][:min_val_samples].astype(np.float32)
    y_test = loaded_data['ask']['y_test'][:min_test_samples].astype(np.float32)
    
    # Prepare target dictionary
    y_train_dict = {
        "regression_output_1": y_train[:, 0],
        "regression_output_2": y_train[:, 1],
        "classification_output": y_train[:, 2],
    }
    y_val_dict = {
        "regression_output_1": y_val[:, 0],
        "regression_output_2": y_val[:, 1],
        "classification_output": y_val[:, 2],
    }
    
    n_categorical_features = int(np.max([
        X_train['categorical_input'].max(),
        X_val['categorical_input'].max(),
        X_test['categorical_input'].max(),
    ])) + 1
    
    # Define input shapes
    numeric_shapes = {
        'ask': X_train['ask_input'].shape[1:],
        'bid': X_train['bid_input'].shape[1:],
        'iv': X_train['iv_input'].shape[1:],
        'trades': X_train['trades_input'].shape[1:],
    }
    
    print(f"\nData shapes:")
    for key, shape in numeric_shapes.items():
        print(f"  {key}: {shape}")
    print(f"  categorical features: {n_categorical_features}")
    print(f"  train samples: {y_train.shape[0]}")
    print(f"  val samples: {y_val.shape[0]}")
    
    # ============== KERAS TUNER SETUP ==============
    tuner = kt.BayesianOptimization(
        lambda hp: build_model(hp, numeric_shapes, n_categorical_features),
        objective=kt.Objective("val_loss", direction="min"),
        max_trials=20,
        executions_per_trial=2,
        directory='keras_tuner_dir',
        project_name='multi_branch_cnn_attention',
        overwrite=True  # Set to True to start fresh
    )
    
    print("\n" + "="*50)
    print("HYPERPARAMETER SEARCH SPACE")
    print("="*50)
    tuner.search_space_summary()
    
    # Callbacks
    early_stopping = tf.keras.callbacks.EarlyStopping(
        monitor='val_loss',
        patience=10,
        restore_best_weights=True,
        verbose=1
    )
    
    reduce_lr = tf.keras.callbacks.ReduceLROnPlateau(
        monitor='val_loss',
        factor=0.5,
        patience=5,
        min_lr=1e-6,
        verbose=1
    )
    
    print("\n" + "="*50)
    print("STARTING HYPERPARAMETER SEARCH")
    print("="*50)
    
    tuner.search(
        X_train,
        y_train_dict,
        validation_data=(X_val, y_val_dict),
        epochs=50,
        batch_size=32,
        callbacks=[early_stopping, reduce_lr],
        verbose=1
    )
    
    print("\n" + "="*50)
    print("SEARCH RESULTS")
    print("="*50)
    tuner.results_summary()
    
    # Get best model
    best_model = tuner.get_best_models(num_models=1)[0]
    best_model.save("multi_branch_cnn_attention_best.keras")
    print("\n✓ Best model saved to: multi_branch_cnn_attention_best.keras")
    
    # Get best hyperparameters
    best_hp = tuner.get_best_hyperparameters(num_trials=1)[0]
    print("\n" + "="*50)
    print("BEST HYPERPARAMETERS")
    print("="*50)
    for param, value in best_hp.values.items():
        print(f"  {param}: {value}")
    
    # Evaluate on test set
    print("\n" + "="*50)
    print("EVALUATING ON TEST SET")
    print("="*50)
    
    y_test_dict = {
        "regression_output_1": y_test[:, 0],
        "regression_output_2": y_test[:, 1],
        "classification_output": y_test[:, 2],
    }
    
    test_results = best_model.evaluate(X_test, y_test_dict, verbose=1)
    print("\nTest Results:")
    for metric_name, value in zip(best_model.metrics_names, test_results):
        print(f"  {metric_name}: {value:.4f}")
    
    # Save model architecture plot if graphviz available
    try:
        tf.keras.utils.plot_model(
            best_model, 
            to_file='model_architecture.png',
            show_shapes=True,
            show_layer_names=True,
            rankdir='TB',
            dpi=96
        )
        print("\n✓ Model architecture saved to: model_architecture.png")
    except:
        print("\n⚠ Could not save model architecture plot (graphviz not installed)")


if __name__ == "__main__":
    main()