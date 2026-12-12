"""
Inference pipeline for sol21: Habitat region visualization.
"""

# ===== Step 3: Habitat feature visualization =====

def run_habitat_viz(path2npy=None, with_voxels=True, sample_ratio=0.01):
    """
    Visualize habitat clustering results from a .npy cluster file.
    path2npy: path to the clusters.npy file (default: habitat/cluster_3/clusters.npy).
    """
    from config import get_param  # unified config loader
    from utils.habitat import habitat_viz

    path2npy = path2npy or get_param('habitat_npy', 'habitat/cluster_3/clusters.npy')
    habitat_viz(path2npy, with_voxels=with_voxels, sample_ratio=sample_ratio)
    print(f"Habitat visualization complete: {path2npy}")


if __name__ == '__main__':
    run_habitat_viz()
