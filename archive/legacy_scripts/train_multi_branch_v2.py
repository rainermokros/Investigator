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
import gc

# ============== ENABLE MIXED PRECISION ==============
# This uses float16 for faster computation and lower memory usage
# while maintaining float32 for numerical stability where needed
policy = tf.keras.mixed_precision.Policy('mixed_float16')
tf.keras.mixed_precision.set_global_policy(policy)
print(f'Compute dtype: {policy.compute_dtype}')
print(f'Variable dtype: {policy.variable_dtype}')

# ============== GPU MEMORY CONFIGURATION ==============
gpus = tf.config.list_physical_devices('GPU')
if gpus:
    try:
        # Enable memory growth to prevent TF from allocating all GPU memory at once
        for gpu in gpus:
            tf.config.experimental.set_memory_growth(gpu, True)
        
        # Optional: Set a memory limit (e.g., 20GB of your 24GB)
        # tf.config.set_logical_device_configuration(
        #     gpus[0],
        #     [tf.config.LogicalDeviceConfiguration(memory_limit=20480)]
        # )
        
        print(f"GPU Memory Growth Enabled on {len(gpus)} GPU(s)")
    except RuntimeError as e:
        print(e)


def residual_cnn_block(x, filters, kernel_size, dropout_rate=0.3, l2_reg=1e-4):
    """Residual CNN block with batch normalization"""
    conv1 = Conv1D(filters=filters, kernel_size=kernel_size, padding='same', 
                   kernel_regularizer=l2(l2_reg))(x)
    bn1 = BatchNormalization()(conv1)
    act1 = tf.keras.activations.relu(bn1)
    drop1 = Dropout(dropout_rate)(act1)
    
    conv2 = Conv1D(filters=filters, kernel_size=kernel_size, padding='same',
                   kernel_regularizer=l2(l2_reg))(drop1)
    bn2 = BatchNormalization()(conv2)
    
    if x.shape[-1] != filters:
        x = Conv1D(filters=filters, kernel_size=1, padding='same')(x)
    
    added = Add()([x, bn2])
    activated = tf.keras.activations.relu(added)
    
    return activated


def create_branch_network(input_layer, name_prefix, hps):
    """Create a specialized branch using a shared set of hyperparameters."""
    
    x = input_layer
    
    # Stack of residual CNN blocks with increasing filters
    for i in range(hps['n_blocks']):
        filters = hps['initial_filters'] * (2 ** min(i, 2))
        x = residual_cnn_block(x, filters, hps['kernel_size'], hps['dropout_rate'])
        
        # Add pooling after every 2 blocks to reduce temporal dimension
        if (i + 1) % 2 == 0 and i < hps['n_blocks'] - 1:
            x = MaxPooling1D(pool_size=2)(x)
    
    # Multi-head attention for temporal dependencies
    attention_output = MultiHeadAttention(
        num_heads=hps['n_heads'], 
        key_dim=x.shape[-1] // hps['n_heads'],
        dropout=hps['dropout_rate']
    )(x, x)
    
    # Add & Norm
    x = Add()([x, attention_output])
    x = LayerNormalization()(x)
    
    # Global pooling
    pooled = GlobalAveragePooling1D()(x)
    
    # Dense layers for further feature extraction
    dense = Dense(hps['dense_units'], activation='relu', kernel_regularizer=l2(1e-4))(pooled)
    dense = Dropout(hps['dropout_rate'])(dense)
    dense = BatchNormalization()(dense)
    
    return dense


def build_model(hp, numeric_shapes, n_categorical_features):
    """Multi-branch architecture for parallel processing of different data types"""

    # ============= SHARED BRANCH HYPERPARAMETERS =============
    # Define hyperparameters once and reuse for all branches to ensure a stable architecture
    shared_branch_hps = {
        'n_blocks': hp.Int('shared_n_blocks', min_value=2, max_value=8, default=4),
        'initial_filters': hp.Int('shared_initial_filters', min_value=32, max_value=64, step=8, default=48),
        'kernel_size': hp.Choice('shared_kernel_size', values=[5, 7], default=7),
        'dropout_rate': hp.Float('shared_dropout', min_value=0.2, max_value=0.5, step=0.1, default=0.3),
        'n_heads': hp.Choice('shared_n_heads', values=[2, 4], default=4),
        'dense_units': hp.Int('shared_branch_dense_units', min_value=64, max_value=256, step=64, default=128)
    }

    # Input layers
    ask_input = Input(shape=numeric_shapes['ask'], name="ask_input", dtype=tf.float16)
    bid_input = Input(shape=numeric_shapes['bid'], name="bid_input", dtype=tf.float16)
    iv_input = Input(shape=numeric_shapes['iv'], name="iv_input", dtype=tf.float16)
    trades_input = Input(shape=numeric_shapes['trades'], name="trades_input", dtype=tf.float16)
    
    # Parallel branches now use the same hyperparameters for stability
    ask_branch = create_branch_network(ask_input, 'ask', shared_branch_hps)
    bid_branch = create_branch_network(bid_input, 'bid', shared_branch_hps)
    iv_branch = create_branch_network(iv_input, 'iv', shared_branch_hps)
    trades_branch = create_branch_network(trades_input, 'trades', shared_branch_hps)
    
    # Cross-branch attention
    branch_features = ask_branch.shape[-1]
    
    reshaper = Reshape((1, -1))
    ask_reshaped = reshaper(ask_branch)
    bid_reshaped = reshaper(bid_branch)
    iv_reshaped = reshaper(iv_branch)
    trades_reshaped = reshaper(trades_branch)
    
    stacked_branches = concatenate([ask_reshaped, bid_reshaped, iv_reshaped, trades_reshaped], axis=1)
    
    cross_attention_heads = hp.Choice('cross_attention_heads', values=[2, 3], default=3)
    cross_attention = MultiHeadAttention(
        num_heads=cross_attention_heads,
        key_dim=branch_features // cross_attention_heads,
        dropout=0.2
    )(stacked_branches, stacked_branches)
    
    cross_attention = Add()([stacked_branches, cross_attention])
    cross_attention = LayerNormalization()(cross_attention)
    cross_attention_flat = Flatten()(cross_attention)
    
    # Fusion layer
    fusion_type = hp.Choice('fusion_type', values=['concat', 'attention_weighted'], default='concat')
    
    if fusion_type == 'concat':
        fused = concatenate([
            ask_branch, bid_branch, iv_branch, trades_branch, 
            cross_attention_flat
        ])
    else:
        all_branches = concatenate([ask_branch, bid_branch, iv_branch, trades_branch])
        fused = concatenate([all_branches, cross_attention_flat])
    
    # Shared deep layers
    n_fusion_layers = hp.Int('n_fusion_layers', min_value=2, max_value=4, default=3)
    fusion_units = hp.Int('fusion_units', min_value=64, max_value=320, step=32, default=256)
    fusion_dropout = hp.Float('fusion_dropout', min_value=0.3, max_value=0.6, step=0.1, default=0.4)
    
    x = fused
    for i in range(n_fusion_layers):
        units = fusion_units // (2 ** i)
        x = Dense(units, activation='relu', kernel_regularizer=l2(1e-4))(x)
        x = Dropout(fusion_dropout)(x)
        x = BatchNormalization()(x)
    
    # Output heads with float32 for numerical stability
    reg1_hidden = Dense(64, activation='relu', kernel_regularizer=l2(1e-4))(x)
    reg1_hidden = Dropout(0.3)(reg1_hidden)
    regression_output_1 = Dense(1, dtype='float32', name="regression_output_1")(reg1_hidden)
    
    reg2_hidden = Dense(64, activation='relu', kernel_regularizer=l2(1e-4))(x)
    reg2_hidden = Dropout(0.3)(reg2_hidden)
    regression_output_2 = Dense(1, dtype='float32', name="regression_output_2")(reg2_hidden)
    
    class_hidden = Dense(64, activation='relu', kernel_regularizer=l2(1e-4))(x)
    class_hidden = Dropout(0.3)(class_hidden)
    classification_output = Dense(1, activation="sigmoid", dtype='float32', name="classification_output")(class_hidden)
    
    model = Model(
        inputs=[ask_input, bid_input, iv_input, trades_input],
        outputs=[regression_output_1, regression_output_2, classification_output],
    )
    
    learning_rate = hp.Choice('learning_rate', values=[1e-4, 5e-4, 1e-3], default=5e-4)
    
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


def create_tf_dataset(X_dict, y_dict, batch_size, shuffle=True):
    """Create TensorFlow dataset for efficient data loading"""
    # Convert to tensors with appropriate dtypes
    X_tensors = {
        'ask_input': tf.convert_to_tensor(X_dict['ask_input'], dtype=tf.float16),
        'bid_input': tf.convert_to_tensor(X_dict['bid_input'], dtype=tf.float16),
        'iv_input': tf.convert_to_tensor(X_dict['iv_input'], dtype=tf.float16),
        'trades_input': tf.convert_to_tensor(X_dict['trades_input'], dtype=tf.float16),
    }
    
    y_tensors = {
        'regression_output_1': tf.convert_to_tensor(y_dict['regression_output_1'], dtype=tf.float32),
        'regression_output_2': tf.convert_to_tensor(y_dict['regression_output_2'], dtype=tf.float32),
        'classification_output': tf.convert_to_tensor(y_dict['classification_output'], dtype=tf.float32),
    }
    
    dataset = tf.data.Dataset.from_tensor_slices((X_tensors, y_tensors))
    
    if shuffle:
        dataset = dataset.shuffle(buffer_size=10000, reshuffle_each_iteration=True)
    
    dataset = dataset.batch(batch_size)
    dataset = dataset.prefetch(tf.data.AUTOTUNE)
    
    return dataset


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
        data_type = file.split('_')[-1].replace('.npz', '')
        loaded_data[data_type] = np.load(file, allow_pickle=True)

    # Find minimum samples to ensure data alignment
    train_counts = [d['X_train_numeric'].shape[0] for d in loaded_data.values()]
    train_counts.append(loaded_data['ask']['y_train'].shape[0])
    
    val_counts = [d['X_val_numeric'].shape[0] for d in loaded_data.values()]
    val_counts.append(loaded_data['ask']['y_val'].shape[0])

    test_counts = [d['X_test_numeric'].shape[0] for d in loaded_data.values()]
    test_counts.append(loaded_data['ask']['y_test'].shape[0])

    min_train_samples = min(train_counts)
    min_val_samples = min(val_counts)
    min_test_samples = min(test_counts)
    
    # Prepare data dictionaries - use float16 for features
    X_train = {}
    X_val = {}
    X_test = {}
    
    for data_type in ['ask', 'bid', 'iv', 'trades']:
        X_train[f'{data_type}_input'] = loaded_data[data_type]['X_train_numeric'][:min_train_samples].astype(np.float16)
        X_val[f'{data_type}_input'] = loaded_data[data_type]['X_val_numeric'][:min_val_samples].astype(np.float16)
        X_test[f'{data_type}_input'] = loaded_data[data_type]['X_test_numeric'][:min_test_samples].astype(np.float16)
    
    # Targets stay float32 for numerical stability
    y_train = loaded_data['ask']['y_train'][:min_train_samples].astype(np.float32)
    y_val = loaded_data['ask']['y_val'][:min_val_samples].astype(np.float32)
    y_test = loaded_data['ask']['y_test'][:min_test_samples].astype(np.float32)
    
    # Clear original loaded data from memory
    del loaded_data
    gc.collect()
    
    # Prepare target dictionaries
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
    
    numeric_shapes = {
        'ask': X_train['ask_input'].shape[1:],
        'bid': X_train['bid_input'].shape[1:],
        'iv': X_train['iv_input'].shape[1:],
        'trades': X_train['trades_input'].shape[1:],
    }
    
    print(f"\nData shapes:")
    for key, shape in numeric_shapes.items():
        print(f"  {key}: {shape}")
    print(f"  train samples: {y_train.shape[0]}")
    print(f"  val samples: {y_val.shape[0]}")
    
    # Create TensorFlow datasets for efficient GPU usage
    batch_size = 64  # Increased from 32 since we're using float16
    train_dataset = create_tf_dataset(X_train, y_train_dict, batch_size, shuffle=True)
    val_dataset = create_tf_dataset(X_val, y_val_dict, batch_size, shuffle=False)
    
    # Clear numpy arrays from CPU memory
    del X_train, y_train_dict
    gc.collect()
    
    # Keras Tuner setup
    # Pass a dummy value for n_categorical_features, it's not used by the model anymore
    tuner = kt.BayesianOptimization(
        lambda hp: build_model(hp, numeric_shapes, n_categorical_features=0),
        objective=kt.Objective("val_loss", direction="min"),
        max_trials=20,
        executions_per_trial=2,
        directory='keras_tuner_dir',
        project_name='multi_branch_cnn_attention',
        overwrite=True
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
    
    # Use datasets instead of numpy arrays
    tuner.search(
        train_dataset,
        validation_data=val_dataset,
        epochs=50,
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
    
    test_dataset = create_tf_dataset(X_test, y_test_dict, batch_size, shuffle=False)
    
    test_results = best_model.evaluate(test_dataset, verbose=1)
    print("\nTest Results:")
    for metric_name, value in zip(best_model.metrics_names, test_results):
        print(f"  {metric_name}: {value:.4f}")
    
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