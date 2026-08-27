from __future__ import annotations

import os
import sqlite3
import uuid
from io import BytesIO
from pathlib import Path

from flask import Flask, abort, flash, redirect, render_template, request, send_file, session, url_for

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SQLE_SECRET", "change-this-for-production")
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024
DATABASES: dict[str, sqlite3.Connection] = {}


def connect() -> sqlite3.Connection:
    token = session.get("database_token")
    if not token or token not in DATABASES:
        abort(400, "Open a SQLite database first.")
    return DATABASES[token]


def tables(conn: sqlite3.Connection) -> list[str]:
    return [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
    )]


def quote_identifier(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        upload = request.files.get("database")
        if not upload or not upload.filename:
            flash("Choose a SQLite database file.", "error")
            return redirect(url_for("index"))
        filename = Path(upload.filename).name
        suffix = Path(filename).suffix.lower()
        if suffix not in {".db", ".sqlite", ".sqlite3", ".db3"}:
            flash("Please upload a .db, .sqlite, .sqlite3, or .db3 file.", "error")
            return redirect(url_for("index"))
        try:
            conn = sqlite3.connect(":memory:", check_same_thread=False)
            conn.deserialize(upload.read())
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA schema_version").fetchone()
        except sqlite3.DatabaseError:
            flash("That file is not a readable SQLite database.", "error")
            return redirect(url_for("index"))
        token = uuid.uuid4().hex
        DATABASES[token] = conn
        session["database_token"] = token
        session["database_name"] = filename
        db_tables = tables(conn)
        return redirect(url_for("table_view", table=db_tables[0]) if db_tables else url_for("browse"))
    if session.get("database_token") in DATABASES:
        return redirect(url_for("browse"))
    return render_template("index.html", tables=[])


@app.route("/browse")
def browse():
    conn = connect()
    db_tables = tables(conn)
    if db_tables:
        return redirect(url_for("table_view", table=db_tables[0]))
    return render_template("index.html", tables=[], database=session.get("database_name"))


@app.post("/save")
def save_database():
    conn = connect()
    data = conn.serialize()
    name = Path(session.get("database_name", "database.sqlite")).stem + ".sqlite"
    return send_file(BytesIO(data), as_attachment=True, download_name=name, mimetype="application/vnd.sqlite3")


@app.route("/table/<table>", methods=["GET", "POST"])
def table_view(table: str):
    with connect() as conn:
        available = tables(conn)
        if table not in available:
            abort(404)
        qtable = quote_identifier(table)
        columns = [r["name"] for r in conn.execute(f"PRAGMA table_info({qtable})")]
        if request.method == "POST":
            values = [request.form.get(f"value_{i}", "") for i in range(len(columns))]
            conn.execute(
                f"INSERT INTO {qtable} ({', '.join(map(quote_identifier, columns))}) VALUES ({', '.join('?' for _ in columns)})",
                values,
            )
            conn.commit()
            flash("Row added.", "success")
            return redirect(url_for("table_view", table=table))
        rows = conn.execute(f"SELECT rowid AS _sqle_rowid, * FROM {qtable} LIMIT 500").fetchall()
        return render_template("table.html", table=table, tables=available, columns=columns, rows=rows)


@app.post("/table/<table>/row/<int:rowid>")
def update_row(table: str, rowid: int):
    with connect() as conn:
        if table not in tables(conn):
            abort(404)
        qtable = quote_identifier(table)
        columns = [r["name"] for r in conn.execute(f"PRAGMA table_info({qtable})")]
        assignments = ", ".join(f"{quote_identifier(c)} = ?" for c in columns)
        values = [request.form.get(f"value_{i}", "") for i in range(len(columns))]
        conn.execute(f"UPDATE {qtable} SET {assignments} WHERE rowid = ?", [*values, rowid])
        conn.commit()
    flash("Row saved.", "success")
    return redirect(url_for("table_view", table=table))


@app.post("/table/<table>/row/<int:rowid>/delete")
def delete_row(table: str, rowid: int):
    with connect() as conn:
        if table not in tables(conn):
            abort(404)
        conn.execute(f"DELETE FROM {quote_identifier(table)} WHERE rowid = ?", (rowid,))
        conn.commit()
    flash("Row deleted.", "success")
    return redirect(url_for("table_view", table=table))


if __name__ == "__main__":
    app.run(debug=True)
