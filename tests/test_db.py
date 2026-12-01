
from sqlalchemy import text

from app.db.postgres import engine


def test_connection():
    with engine.connect() as connection:
        result = connection.execute(text("SELECT version()"))
        print(result.scalar())
        

from sqlalchemy import text
from app.db.postgres import engine

with engine.connect() as conn:
    print(conn.execute(text("SELECT current_database()")).scalar())
    print(conn.execute(text("SELECT current_schema()")).scalar())


if __name__ == "__main__":
    test_connection()
