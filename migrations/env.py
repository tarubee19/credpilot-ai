from alembic import context

from credpilot import db
from credpilot.models import Base

target_metadata = Base.metadata

if context.is_offline_mode():
    context.configure(url=db.database_url(), target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    with db.get_engine().connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata,
                          include_schemas=False)
        with context.begin_transaction():
            context.run_migrations()
