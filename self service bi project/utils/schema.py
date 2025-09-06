# schema_manager.py
import sqlite3
import streamlit as st

class SchemaManager:
    def __init__(self, conn):
        self.conn = conn

    def detect_schema(self):
        """
        Detect tables, columns, and foreign key relationships
        from the SQLite connection.
        Returns a string schema for SQL generation prompts.
        """
        schema_lines = []
        relationships = []

        cur = self.conn.cursor()
        # Get all tables
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name;")
        tables = [row[0] for row in cur.fetchall()]

        for table in tables:
            cur.execute(f"PRAGMA table_info('{table}');")
            cols = [row[1] for row in cur.fetchall()]
            schema_lines.append(f"- {table}({', '.join(cols)})")

            # Check foreign key relationships
            cur.execute(f"PRAGMA foreign_key_list('{table}')")
            fks = cur.fetchall()
            for fk in fks:
                # fk = (id, seq, table, from, to, on_update, on_delete, match)
                relationships.append(f"{table}.{fk[3]} = {fk[2]}.{fk[4]}")

        # Combine schema + relationships
        if relationships:
            schema_lines.append("\nRelationships:")
            schema_lines.extend(relationships)

        return "\n".join(schema_lines)
