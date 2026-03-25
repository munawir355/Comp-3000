import os

class Config:
    SECRET_KEY = 'cyberaware-secret-key-2024'
    MYSQL_HOST = 'localhost'
    MYSQL_USER = 'root'
    MYSQL_PASSWORD = '1234'
    MYSQL_DB = 'cyberaware_db'
    UPLOAD_FOLDER = 'static/uploads'
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024
    DATASET_PATH = r'C:\Users\Naveed PC\Desktop\Senior Projects All\UK Project\SME\phishing_email_dataset_v2.csv'
    MODEL_PATH = os.path.join(os.path.dirname(__file__), 'ml', 'phishing_model.pkl')
