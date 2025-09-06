# data_manager.py

import sqlite3
import pandas as pd
import streamlit as st
import os
import tempfile
import re

class DataManager:
    def __init__(self, conn):
        self.conn = conn
        self.max_date = None
        self.uploaded_tables = []

    def upload_files(self, files):
        all_dates = []
        self.uploaded_tables = []

        for file in files:
            st.info(f"📥 Uploading file: {file.name}")

            # === SQLite DB Handling (no cleaning) ===
            if file.name.endswith(".db"):
                with tempfile.NamedTemporaryFile(delete=False, suffix=".db") as tmp_file:
                    tmp_file.write(file.read())
                    tmp_file_path = tmp_file.name

                db_conn = sqlite3.connect(tmp_file_path)
                cur = db_conn.cursor()
                cur.execute("SELECT name FROM sqlite_master WHERE type='table';")
                tables = [row[0] for row in cur.fetchall()]

                if not tables:
                    st.warning(f"⚠️ No tables found in DB: {file.name}")
                    continue

                for t in tables:
                    if t.startswith("sqlite_"):
                        continue
                    try:
                        df = pd.read_sql_query(f"SELECT * FROM {t} LIMIT 10000", db_conn)
                        df = self.clean_column_names(df)
                        table_name = self.sanitize_name(t)
                        df.to_sql(table_name, self.conn, if_exists="replace", index=False)
                        self.uploaded_tables.append(table_name)

                        st.subheader(f"📂 Table: {table_name}")
                        st.write(f"Shape: {df.shape}")
                        st.dataframe(df.head(5))

                        # Track max date
                        for col in df.columns:
                            if 'date' in col.lower():
                                try:
                                    df[col] = pd.to_datetime(df[col], errors='coerce')
                                    if df[col].notnull().any():
                                        all_dates.append(df[col].max())
                                except:
                                    continue
                    except Exception as e:
                        st.error(f"❌ Error reading table '{t}': {e}")

                db_conn.close()
                st.success(f"✅ Imported tables from DB: {file.name}")
                continue

            # === CSV/Excel/JSON Handling (with cleaning) ===
            try:
                if file.name.endswith(".csv"):
                    df = pd.read_csv(file)
                elif file.name.endswith((".xlsx", ".xls")):
                    df = pd.read_excel(file)
                elif file.name.endswith(".json"):
                    df = pd.read_json(file)
                else:
                    st.warning(f"⚠️ Unsupported file type: {file.name}")
                    continue
            except Exception as e:
                st.error(f"❌ Error reading file {file.name}: {e}")
                continue

            st.subheader(f"📄 Preview Before Cleaning: {file.name}")
            st.write(f"Shape: {df.shape}")
            st.dataframe(df.head(5))

            # Clean column names & data
            df = self.clean_column_names(df)
            df = self.clean_csv_data(df)

            st.subheader(f"✅ Cleaned Data: {file.name}")
            st.write(f"Shape: {df.shape}")
            st.dataframe(df.head(5))

            table_name = self.sanitize_name(os.path.splitext(file.name)[0])
            try:
                df.to_sql(table_name, self.conn, if_exists="replace", index=False)
                self.uploaded_tables.append(table_name)

                for col in df.columns:
                    if 'date' in col.lower():
                        try:
                            df[col] = pd.to_datetime(df[col], errors='coerce')
                            if df[col].notnull().any():
                                all_dates.append(df[col].max())
                        except:
                            continue
            except Exception as e:
                st.error(f"❌ Error saving to SQL: {e}")
                continue

        if all_dates:
            all_dates = pd.to_datetime(all_dates, errors='coerce')
            self.max_date = max(all_dates)

        if self.uploaded_tables:
            st.success(f"✅ Uploaded tables: {', '.join(self.uploaded_tables)}")
        else:
            st.warning("⚠️ No tables uploaded from the provided files.")

        return self.max_date

    def clean_column_names(self, df):
        """
        Clean column names: lowercase, strip, replace spaces and special chars
        """
        df.columns = [
            re.sub(r'\W+', '_', col.strip().lower()) for col in df.columns
        ]
        return df

    def clean_csv_data(self, df):
        """
        Clean CSV/Excel data only:
        - Fill numeric nulls with median
        - Fill categorical nulls with mode
        - Convert 'date' columns to datetime (keep format)
        - Remove special chars from string columns
        - Drop duplicates
        """
        for col in df.columns:
            if pd.api.types.is_numeric_dtype(df[col]):
                if df[col].notnull().any():
                    df[col] = df[col].fillna(df[col].median())
                else:
                    df[col] = df[col].fillna(0)

            elif pd.api.types.is_object_dtype(df[col]):
                # Handle potential date columns
                if 'date' in col.lower():
                    try:
                        df[col] = pd.to_datetime(df[col], errors='coerce')
                        if df[col].notnull().any():
                            mode_val = df[col].mode()
                            if not mode_val.empty:
                                df[col] = df[col].fillna(mode_val[0])
                        else:
                            df[col] = df[col].fillna(pd.NaT)
                    except:
                        df[col] = df[col].fillna("Unknown")
                else:
                    df[col] = df[col].astype(str).str.replace(r'[^\w\s]', '', regex=True).str.strip()
                    mode_val = df[col].mode()
                    df[col] = df[col].fillna(mode_val[0] if not mode_val.empty else "Unknown")

        df.drop_duplicates(inplace=True)
        df = df.infer_objects()
        return df

    def sanitize_name(self, name):
        """
        Sanitize file/table name: lowercase, remove special chars, replace spaces
        """
        name = name.strip().lower()
        name = re.sub(r'\W+', '_', name)
        name = re.sub(r'_+', '_', name)
        name = name.strip('_')
        return name
