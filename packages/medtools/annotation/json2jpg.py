import glob
import os
import warnings

from tqdm import tqdm

warnings.filterwarnings("ignore")


json2dataset_path = '/tong12/fuke_gengxing'
# activate_labelme = r"activate labelme"
# os.system(activate_labelme)
os.chdir(json2dataset_path)


def json2pic(json_path, save_path):
    if isinstance(json_path, str):
        json_list = glob.glob("%s/*.json" % json_path)
    elif isinstance(json_path, list):
        json_list = json_path
    with tqdm(total=len(json_list)) as pbar:
        for i in json_list:
            per_save_path = os.path.join(save_path, os.path.basename(i).split('.')[0])
            os.mkdir(per_save_path)

            json_to_dataset = r"python json_to_dataset.py "
            run = json_to_dataset + i + ' -o ' + per_save_path
            os.system(run)

            pbar.update(1)


if __name__ == '__main__':
    json_files_path = '/tong12/HD/face_json'
    save_path = '/tong12/HD/face_png'
    json2pic(json_files_path, save_path)
