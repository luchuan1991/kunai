from utils.habitat import habitat_viz

path2npy = r'habitat/cluster_3/clusters.npy'
habitat_viz(path2npy, with_voxels=True, sample_ratio=0.01)

