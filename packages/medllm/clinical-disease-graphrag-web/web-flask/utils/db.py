import os
import hashlib
import sqlite3
from datetime import datetime, timedelta
from config import DB_PATH

# 初始账号密码（通过 .env 或环境变量配置，生产环境务必修改）
ADMIN_INITIAL_PASSWORD = os.environ.get('ADMIN_INITIAL_PASSWORD', '123456')
TEST_INITIAL_PASSWORD = os.environ.get('TEST_INITIAL_PASSWORD', '123456')


def _md5(text):
    """计算 MD5 哈希（与 utils.models.encrypt_password 保持一致）"""
    return hashlib.md5(text.encode()).hexdigest()


class Database:
    def __init__(self):
        # 数据库文件路径
        self.db_path = DB_PATH
        self.initialize_db()

    def initialize_db(self):
        """初始化数据库，创建表结构"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # 创建用户表
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS user (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username VARCHAR(50) NOT NULL UNIQUE,
            password VARCHAR(100) NOT NULL,
            real_name VARCHAR(50),
            phone VARCHAR(20),
            email VARCHAR(100),
            avatar_bucket VARCHAR(50),
            avatar_object_key VARCHAR(255),
            role INTEGER NOT NULL DEFAULT 0,
            status INTEGER NOT NULL DEFAULT 1,
            create_time TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            update_time TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        ''')
        
        # 创建文档表
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS document (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title VARCHAR(255) NOT NULL,
            filename VARCHAR(255) NOT NULL,
            file_type VARCHAR(20) NOT NULL,
            file_size INTEGER NOT NULL,
            content TEXT,
            summary TEXT,
            file_bucket VARCHAR(50),
            file_object_key VARCHAR(255),
            user_id INTEGER NOT NULL,
            user_name VARCHAR(50),
            is_graph_built INTEGER NOT NULL DEFAULT 0,
            create_time TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            update_time TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES user (id)
        )
        ''')

        # 创建会话表
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS conversation (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title VARCHAR(255) NOT NULL,
            user_id INTEGER NOT NULL,
            user_name VARCHAR(50),
            create_time TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            update_time TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES user (id)
        )
        ''')

        # 创建问答历史表
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS qa_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conversation_id INTEGER NOT NULL,
            question TEXT NOT NULL,
            answer TEXT,
            related_entities TEXT,
            graph_context TEXT,
            disease_info_matches TEXT,
            disease_case_matches TEXT,
            keywords TEXT,
            image_bucket VARCHAR(50),
            image_object_key VARCHAR(255),
            image_url VARCHAR(500),
            user_id INTEGER NOT NULL,
            user_name VARCHAR(50),
            create_time TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (conversation_id) REFERENCES conversation (id) ON DELETE CASCADE,
            FOREIGN KEY (user_id) REFERENCES user (id)
        )
        ''')

        # 检查是否有管理员用户，如果没有则创建
        cursor.execute("SELECT COUNT(*) FROM user WHERE username = 'admin'")
        if cursor.fetchone()[0] == 0:
            # 添加管理员用户（初始密码由 ADMIN_INITIAL_PASSWORD 环境变量控制）
            cursor.execute('''
            INSERT INTO user (username, password, real_name, phone, email, role, status)
            VALUES ('admin', ?, '系统管理员', '12345678901', 'admin@example.com', 1, 1)
            ''', (_md5(ADMIN_INITIAL_PASSWORD),))

            # 添加测试用户（初始密码由 TEST_INITIAL_PASSWORD 环境变量控制）
            cursor.execute('''
            INSERT INTO user (username, password, real_name, phone, email, role, status)
            VALUES ('test', ?, '测试用户', '12345678902', 'test@example.com', 0, 1)
            ''', (_md5(TEST_INITIAL_PASSWORD),))

        # 创建临床病种基本信息表
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS disease (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            disease_code VARCHAR(50) NOT NULL,
            disease_name VARCHAR(100) NOT NULL,
            disease_name_en VARCHAR(100),
            pathogen_type VARCHAR(50),
            severity_level VARCHAR(50),
            affected_plants TEXT,
            distribution_area TEXT,
            occurrence_season VARCHAR(100),
            symptoms TEXT,
            prevention_methods TEXT,
            economic_loss REAL,
            description TEXT,
            image_bucket VARCHAR(50),
            image_object_key VARCHAR(255),
            create_time TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            update_time TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        ''')

        # 创建临床病种案例表
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS disease_case (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            disease_id INTEGER NOT NULL,
            case_title VARCHAR(255) NOT NULL,
            case_date TIMESTAMP,
            location VARCHAR(255),
            plant_type VARCHAR(100),
            infection_area REAL,
            severity_level VARCHAR(50),
            description TEXT,
            economic_loss REAL,
            treatment_method TEXT,
            treatment_result VARCHAR(100),
            images TEXT,
            data_source VARCHAR(255),
            create_time TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            update_time TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (disease_id) REFERENCES disease (id) ON DELETE CASCADE
        )
        ''')

        # 检查临床病种信息表是否为空，如果为空则初始化示例数据
        cursor.execute("SELECT COUNT(*) FROM disease")
        if cursor.fetchone()[0] == 0:
            # 插入临床病种基本信息
            disease_data = [
                (
                    'MN-001',
                    '膜性肾病',
                    'Membranous Nephropathy',
                    '自身免疫（抗 PLA2R 抗体介导）',
                    '中重度',
                    '["成人"]',
                    '["全球"]',
                    '无明显季节性',
                    '大量蛋白尿、双下肢水肿、低白蛋白血症、高脂血症',
                    '利妥昔单抗、糖皮质激素联合环磷酰胺、钙调磷酸酶抑制剂',
                    None,
                    '膜性肾病是成人肾病综合征最常见的病因之一，以肾小球上皮下免疫复合物沉积为特征；约70%为原发性（抗 PLA2R 抗体介导），继发性可见于乙肝、狼疮、肿瘤等。',
                    'disease-images',
                    'MN-001-membranous-nephropathy.jpg'
                ),
                (
                    'MN-002',
                    '继发性膜性肾病',
                    'Secondary Membranous Nephropathy',
                    '乙肝病毒感染 / 系统性红斑狼疮 / 恶性肿瘤相关',
                    '中重度',
                    '["成人"]',
                    '["全球"]',
                    '无明显季节性',
                    '蛋白尿、水肿，伴原发疾病相应表现',
                    '针对原发病治疗为主，联合免疫抑制治疗',
                    None,
                    '由乙肝、狼疮、肿瘤等基础疾病继发的膜性肾病，治疗以控制原发病为主，预后与原发病控制情况相关。',
                    'disease-images',
                    'MN-002-secondary-mn.jpg'
                )
            ]

            cursor.executemany('''
            INSERT INTO disease (disease_code, disease_name, disease_name_en, pathogen_type,
                                      severity_level, affected_plants, distribution_area, occurrence_season,
                                      symptoms, prevention_methods, economic_loss, description,
                                      image_bucket, image_object_key)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', disease_data)

            # 插入临床病种案例
            case_data = [
                (
                    1,
                    '原发性膜性肾病伴肾病综合征一例',
                    '2024-03-15 09:30:00',
                    '肾内科门诊',
                    '成人',
                    1.0,
                    '中重度',
                    '患者男性 52 岁，因双下肢水肿 3 周就诊。24 小时尿蛋白定量 6.8g，血清白蛋白 24g/L，抗 PLA2R 抗体阳性（滴度 1:320），肾活检示上皮下免疫复合物沉积，确诊原发性膜性肾病。',
                    None,
                    '利妥昔单抗 1g 两次静脉输注（间隔 2 周），随访 6 个月尿蛋白降至 1.2g/d，抗 PLA2R 抗体滴度显著下降。',
                    '部分缓解',
                    '[]',
                    '临床随访记录'
                )
            ]

            cursor.executemany('''
            INSERT INTO disease_case (disease_id, case_title, case_date, location, plant_type,
                                     infection_area, severity_level, description, economic_loss,
                                     treatment_method, treatment_result, images, data_source)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', case_data)


        conn.commit()
        conn.close()

    def get_connection(self):
        """获取数据库连接"""
        return sqlite3.connect(self.db_path)

    def query(self, sql, params=(), fetchone=False):
        """执行查询SQL并返回结果

        数据库查询封装层 - Database Abstraction Layer
        提供统一的查询接口，自动转换结果为字典格式，简化业务层代码
        """
        conn = self.get_connection()
        # 使用行工厂获取结果为字典
        conn.row_factory = self._dict_factory
        cursor = conn.cursor()
        cursor.execute(sql, params)
        if fetchone:
            result = cursor.fetchone()
        else:
            result = cursor.fetchall()
        conn.close()
        return result

    def execute(self, sql, params=()):
        """执行非查询SQL"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute(sql, params)
        # 获取受影响的行数
        rowcount = cursor.rowcount
        conn.commit()
        conn.close()
        return rowcount

    def execute_many(self, sql, params_list):
        """批量执行SQL"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.executemany(sql, params_list)
        conn.commit()
        conn.close()

    def _dict_factory(self, cursor, row):
        """将查询结果转换为字典格式"""
        d = {}
        timestamp_fields = {
            'create_time', 'update_time', 'generate_time', 'dissipate_time', 'case_date'
        }
        for idx, col in enumerate(cursor.description):
            key = col[0]
            value = row[idx]
            if key in timestamp_fields and value:
                converted = self._convert_to_local_time(value)
                d[key] = converted
            else:
                d[key] = value
        return d

    @staticmethod
    def _convert_to_local_time(value):
        """将UTC时间字符串转换为本地时间（+8小时）"""
        if not value:
            return value
        try:
            dt = datetime.strptime(value, "%Y-%m-%d %H:%M:%S")
            dt += timedelta(hours=8)
            return dt.strftime("%Y-%m-%d %H:%M:%S")
        except Exception:
            return value

# 创建数据库单例
db = Database() 
