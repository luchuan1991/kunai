## 获得视频教程

def zkey_seg(samples, save_dir=None, modal=None, tasks=None, overwrite=False, verbose=False):
    """
    一键分割函数，支持CT和MR图像的多种器官/组织分割任务
    
    Args:
        samples: 输入图像路径，支持以下格式：
            - str: 单个图像文件路径
            - list: 多个图像文件路径的列表
        save_dir: 输出保存目录，默认为None
            - 如果为None，则在每个输入文件同目录下创建 'ZkeySeg' 文件夹保存结果
            - 如果指定路径，则所有结果保存到该目录下
        modal: 模态类型，可选值为 'ct' 或 'mr'，默认为None
            - 如果为None且tasks也为None，则执行所有支持的任务（包括CT和MR）
            - 如果为'ct'，则自动筛选只包含非MR任务（任务名中不含'mr'）
            - 如果为'mr'，则自动筛选只包含MR任务（任务名中含'mr'）
            - 如果同时指定了tasks参数，则modal参数被忽略
        tasks: 指定要执行的分割任务，默认为None
            - 如果为None，则根据modal参数自动选择任务列表
            - 如果为str，则执行单个任务（如 "lung_vessels"）
            - 如果为list，则执行多个任务（如 ["body", "liver_vessels"]）
            - 支持的任务列表见全局变量 supported_tasks
        overwrite: 是否覆盖已有结果，默认为False
            - 如果为False且输出文件已存在，则跳过该样本的处理
            - 如果为True，则重新处理并覆盖已有文件
        verbose: 是否显示详细信息，默认为False
            - 如果为True，则显示分割的详细输出信息
            - 如果为False，则静默执行
    
    Returns:
        None，结果直接保存到文件系统
        
    Raises:
        ValueError: 当modal参数不是'ct'或'mr'时抛出
        AssertionError: 当tasks中包含不支持的任务名称时抛出
        
    Example:
        # 处理单个CT文件，执行所有CT任务
        zkey_seg('patient1_ct.nii.gz', modal='ct')
        
        # 处理多个MR文件，只执行特定任务
        zkey_seg(['patient1_mr.nii', 'patient2_mr.nii'], 
                   save_dir='./results', 
                   tasks=['body_mr', 'vertebrae_mr'])
        
        # 强制覆盖已有结果并显示详细信息
        zkey_seg(['patient_ct.nii.gz'], overwrite=True, verbose=True)
    """

import os

from zkey_algo.mietb.segmentation.SegmentationTools import zkey_seg

sample_dir = r'/mnt/data/20251105-FeDing/CT/images'
save_dir = r'masks_seg'
tasks = 'total'
modal = 'ct'
samples = []
for r, _, fs in os.walk(sample_dir):
    samples.extend([os.path.join(r, f) for f in fs if f.endswith('.nii.gz')])
print(f"一共找到{len(samples)}个样本")
zkey_seg(samples, overwrite=True, verbose=False, tasks=tasks, modal=modal, save_dir=save_dir)

