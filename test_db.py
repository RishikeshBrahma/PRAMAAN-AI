
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from dotenv import set_key
from getpass import getpass
from pathlib import Path

# Supabase database configuration
host = "aws-1-eu-west-1.pooler.supabase.com"
username = "postgres.rzzsmrstfoeeygolwnvy"

# Enter database password securely
password = getpass("Enter database password: ")

# Generate properly formatted database URL
url = URL.create(
    drivername="postgresql+psycopg",
    username=username,
    password=password,
    host=host,
    port=5432,
    database="postgres",
    query={"sslmode": "require"}
)

# Create database engine
engine = create_engine(
    url,
    connect_args={"connect_timeout": 10}
)

try:
    # Verify database connectivity
    with engine.connect() as connection:
        result = connection.execute(text("SELECT 1")).scalar()

        print("Database connection successful!")
        print("Query result:", result)

    # Locate the root .env file
    env_path = Path(__file__).resolve().parent / ".env"

    # Save database URL only after successful connection
    success, _, _ = set_key(
        str(env_path),
        "DATABASE_URL",
        url.render_as_string(hide_password=False)
    )

    if not success:
        raise RuntimeError("Unable to update .env")

    print("DATABASE_URL updated successfully.")
    print("Database configuration completed.")

except Exception as e:
    print("Operation failed:", type(e).__name__)
    print("Check your database credentials and configuration.")

finally:
    engine.dispose()
