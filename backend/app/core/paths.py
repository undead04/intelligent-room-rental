"""Quản lý tập trung toàn bộ đường dẫn thư mục và tập tin trong module Backend & Toàn dự án.

Giúp chuẩn hóa và tái sử dụng, loại bỏ việc lặp lại mã nguồn tính toán đường dẫn tương đối.
"""

from pathlib import Path


APP_DIR = Path(__file__).resolve().parent.parent

BACKEND_DIR = APP_DIR.parent

PROJECT_ROOT = BACKEND_DIR.parent


MODELS_CACHE_DIR = PROJECT_ROOT / "models_cache"

BACKEND_DATA_DIR = BACKEND_DIR / "data"
GEOCODE_CACHE_DB_PATH = BACKEND_DATA_DIR / "geocode_cache.sqlite"


ENV_FILE_PATH = BACKEND_DIR / ".env"
PROJECT_ENV_FILE_PATH = PROJECT_ROOT / ".env"


PROJECT_ROOT_STR = str(PROJECT_ROOT)
BACKEND_DIR_STR = str(BACKEND_DIR)
APP_DIR_STR = str(APP_DIR)
MODELS_CACHE_DIR_STR = str(MODELS_CACHE_DIR)
ENV_FILE_PATH_STR = str(ENV_FILE_PATH)
