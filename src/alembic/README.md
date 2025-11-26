# Postgres migrations.

To run migration.

1. Generate migration script. This will generate a new file under `alembic/versions/`
```
ENV_FOR_DYNACONF=local poetry run alembic revision --autogenerate -m "Your message"
```

2. Run migration.
```
ENV_FOR_DYNACONF=local poetry run alembic upgrade head
```
OR for testing
```
ENV_FOR_DYNACONF=testing poetry run alembic upgrade head
```
