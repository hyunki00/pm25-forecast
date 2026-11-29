"""DB 테이블 (기획서 5장). 개발: SQLite, 배포: PostgreSQL (DATABASE_URL 하나만 바꾸면 됨)."""
import os
from datetime import date, datetime

from dotenv import load_dotenv
from sqlalchemy import Date, DateTime, Float, String, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

load_dotenv()
# .env에 "DATABASE_URL=" 처럼 빈 값이 있어도 SQLite를 쓰도록 or 로 처리
DATABASE_URL = os.getenv("DATABASE_URL") or "sqlite:///./data/pm25.db"
engine = create_engine(DATABASE_URL, pool_pre_ping=True)
Session = sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class Observation(Base):
    """실제 측정값 + 같은 시각 날씨."""
    __tablename__ = "observations"
    district: Mapped[str] = mapped_column(String(10), primary_key=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime, primary_key=True)
    pm25: Mapped[float | None] = mapped_column(Float)
    pm10: Mapped[float | None] = mapped_column(Float)
    temp: Mapped[float | None] = mapped_column(Float)
    humidity: Mapped[float | None] = mapped_column(Float)
    wind_speed: Mapped[float | None] = mapped_column(Float)
    wind_dir: Mapped[float | None] = mapped_column(Float)
    rain: Mapped[float | None] = mapped_column(Float)
    status: Mapped[str | None] = mapped_column(String(20))


class Forecast(Base):
    """예측값. 실제값이 들어오면 pm25_actual · abs_error를 채운다 (어제 예보 채점)."""
    __tablename__ = "forecasts"
    district: Mapped[str] = mapped_column(String(10), primary_key=True)
    issued_at: Mapped[datetime] = mapped_column(DateTime, primary_key=True)
    target_at: Mapped[datetime] = mapped_column(DateTime, primary_key=True)
    pm25_pred: Mapped[float] = mapped_column(Float)
    grade_pred: Mapped[str] = mapped_column(String(10))
    pm25_actual: Mapped[float | None] = mapped_column(Float)
    abs_error: Mapped[float | None] = mapped_column(Float)
    model_version: Mapped[str] = mapped_column(String(30))


class OfficialForecast(Base):
    """에어코리아 공식 예보 (서울 권역 하루 등급). 운영 기간 비교(G9)용."""
    __tablename__ = "official_forecasts"
    target_date: Mapped[date] = mapped_column(Date, primary_key=True)
    grade: Mapped[str] = mapped_column(String(10))
    announced_at: Mapped[datetime | None] = mapped_column(DateTime)


def create_tables():
    if DATABASE_URL.startswith("sqlite"):
        os.makedirs("data", exist_ok=True)
    Base.metadata.create_all(engine)
