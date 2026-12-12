import os
import sys


def get_application_root():
    """获取应用程序根目录（兼容 PyInstaller 打包环境）"""
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


# 加载 .env 环境变量（可选依赖，未安装 python-dotenv 时跳过）
try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(get_application_root(), '.env'))
except ImportError:
    pass

# 服务监听地址与端口
HOST = os.environ.get('FLASK_SERVICE_HOST', '0.0.0.0')
PORT = int(os.environ.get('FLASK_SERVICE_PORT', 5010))

# SQLite 数据库文件路径
DB_PATH = os.path.join(get_application_root(), os.environ.get('DB_PATH', 'disease.db'))

# 临时目录（确保存在）
TEMP_DIR = os.path.join(get_application_root(), os.environ.get('FLASK_TEMP_DIR', 'temp'))
os.makedirs(TEMP_DIR, exist_ok=True)

# 文件存储配置
FILE_STORE_CONFIG = {
    'base_path': os.path.join(get_application_root(), os.environ.get('FILE_STORE_PATH', 'file_store')),
    'access_url': f'http://{HOST}:{PORT}/api/file',
    'allowed_types': [
        'image/jpeg', 'image/png', 'image/gif', 'image/tiff', 'image/bmp',
        'image/x-ms-bmp', 'image/webp', 'image/x-icon', 'image/vnd.microsoft.icon',
        'image/svg+xml', 'image/x-portable-pixmap', 'image/x-portable-graymap',
        'image/x-portable-bitmap', 'image/x-portable-anymap', 'image/x-rgb',
        'application/pdf', 'application/msword',
        'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        'text/plain'
    ],
    'max_size': 1048576000  # 1GB
}
