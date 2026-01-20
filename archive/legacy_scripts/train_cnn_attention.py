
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
)
from tensorflow.keras.models import Model
import keras_tuner as kt

def build_model(hp, numeric_shape, n_categorical_features):
    # Numeric input
    numeric_input = Input(shape=numeric_shape, name="numeric_input")
    
    hp_conv_filters = hp.Int('conv_filters', min_value=32, max_value=128, step=32)
    hp_conv_kernel_size = hp.Choice('conv_kernel_size', values=[3, 5])
    
    cnn_layer = Conv1D(filters=hp_conv_filters, kernel_size=hp_conv_kernel_size, activation="relu")(numeric_input)
    cnn_layer = Conv1D(filters=hp_conv_filters, kernel_size=hp_conv_kernel_size, activation="relu")(cnn_layer)
    cnn_output = GlobalAveragePooling1D()(cnn_layer)

    # Categorical input
    categorical_input = Input(shape=(1,), name="categorical_input")
    
    hp_embedding_output_dim = hp.Int('embedding_output_dim', min_value=10, max_value=50, step=10)
    
    embedding_layer = Embedding(
        input_dim=n_categorical_features, output_dim=hp_embedding_output_dim, name="embedding"
    )(categorical_input)
    embedding_output = Flatten()(embedding_layer)

    # Concatenate features
    concatenated = concatenate([cnn_output, embedding_output])

    # Output layers
    regression_output_1 = Dense(1, name="regression_output_1")(concatenated)
    regression_output_2 = Dense(1, name="regression_output_2")(concatenated)
    classification_output = Dense(1, activation="sigmoid", name="classification_output")(
        concatenated
    )

    model = Model(
        inputs=[numeric_input, categorical_input],
        outputs=[
            regression_output_1,
            regression_output_2,
            classification_output,
        ],
    )

    hp_learning_rate = hp.Choice('learning_rate', values=[1e-2, 1e-3, 1e-4])

    model.compile(
        optimizer=tf.keras.optimizers.Adam(learning_rate=hp_learning_rate),
        loss={
            "regression_output_1": "mse",
            "regression_output_2": "mse",
            "classification_output": "binary_crossentropy",
        },
        metrics={
            "regression_output_1": "mae",
            "regression_output_2": "mae",
            "classification_output": "accuracy",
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
    
    loaded_data = []
    for file in files:
        loaded_data.append(np.load(file, allow_pickle=True))

    max_features = 0
    for data in loaded_data:
        for key in data:
            if 'numeric' in key:
                max_features = max(max_features, data[key].shape[2])
    
    all_data = {
        "X_train_numeric": [],
        "X_train_categorical": [],
        "y_train": [],
        "X_val_numeric": [],
        "X_val_categorical": [],
        "y_val": [],
        "X_test_numeric": [],
        "X_test_categorical": [],
        "y_test": [],
    }

    for data in loaded_data:
        for key in all_data.keys():
            if 'numeric' in key:
                array = data[key]
                if array.shape[2] < max_features:
                    padding = np.zeros((array.shape[0], array.shape[1], max_features - array.shape[2]))
                    array = np.concatenate([array, padding], axis=2)
                all_data[key].append(array)
            else:
                all_data[key].append(data[key])

    for key in all_data.keys():
        all_data[key] = np.concatenate(all_data[key], axis=0)


    X_train_numeric = all_data["X_train_numeric"].astype(np.float32)
    X_train_categorical = all_data["X_train_categorical"].astype(np.int32)
    y_train = all_data["y_train"].astype(np.float32)

    X_val_numeric = all_data["X_val_numeric"].astype(np.float32)
    X_val_categorical = all_data["X_val_categorical"].astype(np.int32)
    y_val = all_data["y_val"].astype(np.float32)

    X_test_numeric = all_data["X_test_numeric"].astype(np.float32)
    X_test_categorical = all_data["X_test_categorical"].astype(np.int32)
    y_test = all_data["y_test"].astype(np.float32)

    n_categorical_features = (
        np.max(
            [
                X_train_categorical.max(),
                X_val_categorical.max(),
                X_test_categorical.max(),
            ]
        )
        + 1
    )

    tuner = kt.RandomSearch(
        lambda hp: build_model(hp, X_train_numeric.shape[1:], n_categorical_features),
        objective=kt.Objective("val_loss", direction="min"),
        max_trials=5,
        executions_per_trial=3,
        directory='keras_tuner_dir',
        project_name='cnn_attention'
    )

    tuner.search_space_summary()

    tuner.search(
        {"numeric_input": X_train_numeric, "categorical_input": X_train_categorical},
        {
            "regression_output_1": y_train[:, 0],
            "regression_output_2": y_train[:, 1],
            "classification_output": y_train[:, 2],
        },
        validation_data=(
            {"numeric_input": X_val_numeric, "categorical_input": X_val_categorical},
            {
                "regression_output_1": y_val[:, 0],
                "regression_output_2": y_val[:, 1],
                "classification_output": y_val[:, 2],
            },
        ),
        epochs=10,
        batch_size=32,
    )

    best_model = tuner.get_best_models(num_models=1)[0]
    best_model.save("cnn_attention_model_tuned.h5")
    print("Tuned model saved to cnn_attention_model_tuned.h5")
    
    tuner.results_summary()


if __name__ == "__main__":
    main()
