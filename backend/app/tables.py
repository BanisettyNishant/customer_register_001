"""The app's own database tables. Add them to ``app_tables``. Core's tables are separate and belong to core."""

from sqlalchemy import JSON, Column, Date, Integer, MetaData, String, Table

app_tables = MetaData()

# What became of each file, one row per finished check, beside core's job. Core keeps the state of the work and the versions;
# this keeps what it has no place for: the reasons a file was refused, its failing rows, and the warnings of a stored file.
loads = Table(
    "loads", app_tables,
    Column("job_id", Integer, primary_key=True, autoincrement=False),
    Column("data_date", Date, nullable=False),
    Column("file_name", String(300), nullable=False),
    Column("version", Integer),  # empty: the file was refused
    Column("warnings", Integer, nullable=False, default=0),
    Column("reasons", JSON(none_as_null=True)),  # [{"reason": words, "rows": how many or null}]
    Column("bad_path", String(500)),  # core's file with every failing row and its reasons
    Column("bad_rows", Integer),
)

# Why a version was deleted. Core keeps that it was, by whom and when, and has no place for the reason.
deletions = Table(
    "deletions", app_tables,
    Column("id", Integer, primary_key=True),
    Column("data_date", Date, nullable=False),
    Column("version", Integer, nullable=False),
    Column("reason", String(500), nullable=False),
)

# The files users sent, until each is removed from the storage: they hold every mobile in full. A load removes its own file when
# it ends. For a load that never ran or was cut off, the timer in timers.py does it, and it needs to know the file.
uploads = Table(
    "uploads", app_tables,
    Column("job_id", Integer, primary_key=True, autoincrement=False),
    Column("path", String(500), nullable=False),
)
