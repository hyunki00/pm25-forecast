"""테스트 공통 설정.

테스트는 진짜 DB(Supabase)를 절대 건드리지 않도록, forecaster.db를 처음 import하기 전에
임시 SQLite 파일로 DATABASE_URL을 바꿔 둔다 (.env의 값보다 먼저 정해지므로 .env는 무시됨).
"""
import os
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="pm25-test-"))
os.environ["DATABASE_URL"] = f"sqlite:///{(_TMP / 'test.db').as_posix()}"
