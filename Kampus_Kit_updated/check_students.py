
from sqlalchemy import text
from backend.database.database import engine

with engine.connect() as connection:
    print("=== ACADEMIC CATALOG ===")

    for table in [
        "academic_departments",
        "academic_courses",
        "academic_semesters",
    ]:
        try:
            rows = connection.execute(
                text(f"SELECT * FROM {table} LIMIT 10")
            ).mappings().all()

            print(f"\n{table}:")
            for row in rows:
                print(dict(row))
        except Exception as error:
            print(f"{table}: Could not read ({error})")

    print("\n=== STUDENTS ===")
    rows = connection.execute(
        text("""
            SELECT id, course, semester, department
            FROM students
        """)
    ).mappings().all()

    for row in rows:
        print(dict(row))