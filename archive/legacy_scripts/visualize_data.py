import numpy as np
import matplotlib.pyplot as plt
import os

def visualize_data():
    data_dir = '/home/bigballs/project/bot'
    files = [f for f in os.listdir(data_dir) if f.startswith('processed_with_embedding_') and f.endswith('.npz')]
    
    if not files:
        print("No processed data files found.")
        return

    print(f"Found files: {files}")

    for filename in files:
        filepath = os.path.join(data_dir, filename)
        print(f"Loading {filename}...")
        try:
            data = np.load(filepath)
            X_train = data['X_train_numeric']
            y_train = data['y_train']
            
            print(f"  X_train shape: {X_train.shape}")
            print(f"  y_train shape: {y_train.shape}")
            
            if len(X_train) == 0:
                print("  Empty data, skipping.")
                continue

            # Plot a few random samples
            num_samples = 3
            indices = np.random.choice(len(X_train), num_samples, replace=False)
            
            fig, axes = plt.subplots(num_samples, 2, figsize=(15, 5 * num_samples))
            fig.suptitle(f"Samples from {filename}", fontsize=16)
            
            for i, idx in enumerate(indices):
                # Features (take the first feature channel for simplicity if multi-channel)
                # Shape is (samples, time_steps, features)
                features = X_train[idx] 
                # If multiple features, just plot the first few
                
                ax_feat = axes[i, 0]
                ax_feat.plot(features[:, 0], label='Feature 0')
                if features.shape[1] > 1:
                    ax_feat.plot(features[:, 1], label='Feature 1', alpha=0.7)
                if features.shape[1] > 2:
                    ax_feat.plot(features[:, 2], label='Feature 2', alpha=0.5)
                
                ax_feat.set_title(f"Sample {idx} - Features (Window Size: {features.shape[0]})")
                ax_feat.legend()
                ax_feat.grid(True)
                
                # Targets
                target = y_train[idx]
                ax_target = axes[i, 1]
                ax_target.bar(['High', 'Low', 'Event'], target)
                ax_target.set_title(f"Sample {idx} - Targets")
                ax_target.grid(True)
                
            plt.tight_layout(rect=[0, 0.03, 1, 0.95])
            output_file = f"visualization_{filename.replace('.npz', '.png')}"
            plt.savefig(output_file)
            print(f"  Saved plot to {output_file}")
            plt.close()
            
        except Exception as e:
            print(f"  Error processing {filename}: {e}")

if __name__ == "__main__":
    visualize_data()
