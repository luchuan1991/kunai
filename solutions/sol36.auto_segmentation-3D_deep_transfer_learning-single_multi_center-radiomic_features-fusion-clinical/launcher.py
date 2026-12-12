import os, sys, time
_HERE = os.path.dirname(os.path.abspath(__file__))
os.environ['MPLBACKEND'] = 'Agg'
os.environ['KMP_DUPLICATE_LIB_OK'] = 'TRUE'
os.environ['MKL_THREADING_LAYER'] = 'SEQUENTIAL'
os.environ['OMP_NUM_THREADS'] = '1'
os.environ['MKL_NUM_THREADS'] = '1'
os.environ['OPENBLAS_NUM_THREADS'] = '1'
# 2号机 zkey_open / 本机 packages/medml 自适应
for _p in ('E:/kunai/zkey_open', 'E:/kunai/packages/medml'):
    if os.path.isdir(_p):
        sys.path.insert(0, _p)
sys.path.insert(0, _HERE)

mode = sys.argv[1] if len(sys.argv) > 1 else 'train'
log_path = os.path.join(_HERE, f'{mode}_log_{int(time.time())}.txt')
_log = open(log_path, 'w', encoding='utf-8', buffering=1)
sys.stdout = _log
sys.stderr = _log
print(f'[launcher] mode={mode} log={os.path.basename(log_path)} cwd={os.getcwd()}', flush=True)

if mode == 'data':
    import dataset; dataset.run_data_split()
elif mode == 'train':
    import train; train.run_all()
elif mode == 'infer':
    import inference; inference.run_3d_gradcam(); inference.run_3d_feature_extraction()
elif mode == 'eval':
    import eval; eval.run_seg_eval(); eval.run_clinical_baseline(); eval.run_clinical_model(); eval.run_nomogram_summary()
else:
    raise SystemExit(f'unknown mode {mode}')
