# Database migrations (Alembic)

The schema is defined by the SQLAlchemy models in `app/models/__init__.py`. Never edit tables by hand.

```bash
cd backend
alembic upgrade head                                   # apply all migrations (Docker does this on start)
alembic revision --autogenerate -m "add column x"      # after changing a model; review the file!
alembic downgrade -1                                   # undo the last migration
```

`DATABASE_URL` is read from the environment / `.env`. `database/schema.sql` is a readable reference
generated from the models (`python ../database/export_schema.py`); Alembic is the source of truth.
