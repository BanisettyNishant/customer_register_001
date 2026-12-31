"""The app's own database tables. Add them to ``app_tables``. Core's tables are separate and belong to core."""

from sqlalchemy import MetaData

app_tables = MetaData()
