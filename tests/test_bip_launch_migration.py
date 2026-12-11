"""BIP 调用记录迁移的数据库兼容性测试。"""

from datetime import datetime
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations


@pytest.fixture
def migration():
    """独立加载迁移，避免与 Alembic 包名冲突。"""
    path = (
        Path(__file__).resolve().parents[1]
        / "alembic/versions/c8f3a1b24e70_add_bip_launch_record.py"
    )
    spec = spec_from_file_location("bip_launch_migration", path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def memory_engine():
    """每个测试使用独立内存数据库。"""
    engine = sa.create_engine("sqlite:///:memory:")
    yield engine
    engine.dispose()


@pytest.mark.parametrize(
    "id_type, application_id",
    [(sa.Integer(), 12), (sa.BigInteger(), 5_000_000_000)],
    ids=["integer", "bigint"],
)
def test_upgrade_preserves_key_type_and_existing_data(
    migration, memory_engine, id_type, application_id, monkeypatch
):
    """迁移兼容已有主键类型，重复执行保留数据，且外键级联生效。"""
    metadata = sa.MetaData()
    application = sa.Table(
        "application", metadata, sa.Column("id", id_type, primary_key=True)
    )
    with memory_engine.begin() as connection:
        connection.exec_driver_sql("PRAGMA foreign_keys=ON")
        metadata.create_all(connection)
        connection.execute(application.insert().values(id=application_id))
        # 部分 ORM 扩展会将 SQLite 的 BIGINT 编译成 INTEGER，以实际表结构为准。
        stored_id_type = sa.inspect(connection).get_columns("application")[0]["type"]
        monkeypatch.setattr(migration, "op", Operations(MigrationContext.configure(connection)))

        migration.upgrade()
        inspector = sa.inspect(connection)
        columns = {col["name"]: col for col in inspector.get_columns("bip_launch_record")}
        assert str(columns["application_id"]["type"]) == str(stored_id_type)
        assert any(
            index["column_names"] == ["application_id", "called_at"]
            for index in inspector.get_indexes("bip_launch_record")
        )

        record = sa.Table("bip_launch_record", sa.MetaData(), autoload_with=connection)
        connection.execute(
            record.insert().values(application_id=application_id, called_at=datetime(2026, 11, 3))
        )
        migration.upgrade()
        assert connection.execute(sa.select(record.c.application_id)).scalar_one() == application_id
        assert connection.execute(sa.select(application.c.id)).scalar_one() == application_id

        connection.execute(application.delete().where(application.c.id == application_id))
        assert connection.execute(sa.select(sa.func.count()).select_from(record)).scalar_one() == 0

        migration.downgrade()
        assert not sa.inspect(connection).has_table("bip_launch_record")
