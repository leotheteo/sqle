# SQLE

Tiny local web GUI for SQLite files.

## Run


pip install -r requirements.txt
python app.py


then open `http://127.0.0.1:5000`, chowose a SQLite database, and select a table.

the app shows the first 500 rows of a selected table and supports adding, changing, and deleting rows. q opened database is kept in memory only; use **save** to download your edited `.sqlite` file.
