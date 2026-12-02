"""uvicorn 진입점: uvicorn app.main:app"""

from app.config import get_settings
from app.factory import create_app

app = create_app(get_settings())
