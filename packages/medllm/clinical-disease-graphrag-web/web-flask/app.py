import os

# 解决 OpenMP 库冲突问题（opencv-python 与系统 OpenMP 共存时需设置）
os.environ['KMP_DUPLICATE_LIB_OK'] = 'TRUE'

from flask import Flask
from flask_cors import CORS
from config import HOST, PORT, FILE_STORE_CONFIG
from routes.health import health_bp
from routes.file import file_bp
from routes.user import user_bp
from routes.document import document_bp
from routes.knowledge_graph import kg_bp
from routes.qa import qa_bp
from routes.disease import disease_bp
from routes.disease_case import disease_case_bp

app = Flask(__name__)
CORS(app)

# 注册路由（URL 前缀已在各路由文件中设置，无需重复设置）
app.register_blueprint(health_bp)
app.register_blueprint(file_bp)
app.register_blueprint(user_bp)
app.register_blueprint(document_bp)
app.register_blueprint(kg_bp)
app.register_blueprint(qa_bp)
app.register_blueprint(disease_bp)
app.register_blueprint(disease_case_bp)


if __name__ == '__main__':
    # 确保基础存储目录存在
    os.makedirs(FILE_STORE_CONFIG['base_path'], exist_ok=True)
    app.run(host=HOST, port=PORT)
