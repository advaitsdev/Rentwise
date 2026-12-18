
"""Safely migrate RentWise to support city-aware rental listings."""

import sqlite3

from src.database import DEFAULT_DB_PATH


def migrate_database(db_path=DEFAULT_DB_PATH):
    connection = sqlite3.connect(db_path)

    try:
        cursor = connection.cursor()

        # Check the existing table structure.
        cursor.execute("PRAGMA table_info(rental_listings)")
        existing_columns = {
            column[1] for column in cursor.fetchall()
        }

        # Add only columns that do not already exist.
        new_columns = {
            "city": "TEXT",
            "state": "TEXT",
            "latitude": "REAL",
            "longitude": "REAL",
        }

        for column_name, column_type in new_columns.items():
            if column_name not in existing_columns:
                cursor.execute(
                    f"ALTER TABLE rental_listings "
                    f"ADD COLUMN {column_name} {column_type}"
                )
                print(f"Added column: {column_name}")

        # Existing records belong to the Bengaluru dataset.
        cursor.execute("""
            UPDATE rental_listings
            SET city = 'Bengaluru',
                state = 'Karnataka'
            WHERE city IS NULL OR city = ''
        """)

        # Improve city/locality search performance.
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_city_locality
            ON rental_listings(city, locality)
        """)

        connection.commit()

        cursor.execute("SELECT COUNT(*) FROM rental_listings")
        total_rows = cursor.fetchone()[0]

        cursor.execute("""
            SELECT city, state, COUNT(*)
            FROM rental_listings
            GROUP BY city, state
        """)
        city_summary = cursor.fetchall()

        print("\nMigration completed successfully.")
        print(f"Total listings preserved: {total_rows}")
        print("\nListings by city:")
        for city, state, count in city_summary:
            print(f"{city}, {state}: {count}")

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


if __name__ == "__main__":
    migrate_database()
