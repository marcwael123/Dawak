import re

import click
import psycopg
from flask.cli import with_appcontext

from .db import APPLICATION_ROLE, DatabaseConfigurationError, connect
from .security import hash_password


@click.command("bootstrap-admin")
@click.option("--db-user", required=True, help="PostgreSQL schema operator role.")
@click.option("--email", required=True)
@click.option("--full-name", required=True)
@click.option("--phone", required=True)
@with_appcontext
def bootstrap_admin(db_user, email, full_name, phone):
    """Create the first administrator from an operator terminal."""
    email = email.strip().lower()
    full_name = full_name.strip()
    phone = phone.strip()
    if (len(email) > 255 or not re.fullmatch(r"[^\s@\x00]+@[^\s@\x00]+\.[^\s@\x00]+", email)
            or not 1 <= len(full_name) <= 150 or not full_name.isprintable()
            or len(phone) > 20 or not re.fullmatch(r"\+?[0-9][0-9 ()-]{6,19}", phone)):
        raise click.ClickException("Enter a valid administrator name, email and phone.")
    if db_user == APPLICATION_ROLE:
        raise click.ClickException("The runtime database role cannot bootstrap an administrator.")

    db_password = click.prompt("Database operator password", hide_input=True)
    try:
        with connect(db_user, db_password) as connection:
            permitted = connection.execute("""
                SELECT current_user <> %s AND pg_has_role(relowner, 'USAGE') AS allowed
                FROM pg_class WHERE oid = 'public.users'::regclass
            """, (APPLICATION_ROLE,)).fetchone()
            if not permitted or not permitted["allowed"]:
                raise click.ClickException("The database role must own the users table or have schema operator authority.")

            password = click.prompt("New administrator password", hide_input=True, confirmation_prompt=True)
            if not 16 <= len(password) <= 128 or not password.strip():
                raise click.ClickException("Use a unique administrator password of 16 to 128 characters.")
            password_hash = hash_password(password)
            with connection.transaction():
                connection.execute("LOCK TABLE public.users IN SHARE ROW EXCLUSIVE MODE")
                if connection.execute("SELECT 1 FROM public.users WHERE role='admin' LIMIT 1").fetchone():
                    raise click.ClickException("An administrator already exists.")
                row = connection.execute("""
                    INSERT INTO public.users (full_name, email, phone, password_hash, role)
                    VALUES (%s, %s, %s, %s, 'admin')
                    ON CONFLICT (lower(email)) DO NOTHING RETURNING id
                """, (full_name, email, phone, password_hash)).fetchone()
                if not row:
                    raise click.ClickException("That email address belongs to an existing user.")
    except (psycopg.Error, DatabaseConfigurationError):
        raise click.ClickException("Administrator bootstrap failed. Check the database, schema and operator credentials.") from None
    click.echo("First administrator created.")
