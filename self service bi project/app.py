import streamlit as st
import sqlite3
from datetime import datetime
import pandas as pd
import os
from dotenv import load_dotenv
import google.generativeai as genai

# --- Import Managers ---
from utils.data import DataManager
from utils.schema import SchemaManager
from utils.token import Token_Manager
from utils.sql import SQLManager
from utils.report import ReportManager

# ---------------- Load Environment Variables ----------------
load_dotenv()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
if not GEMINI_API_KEY:
    raise ValueError("❌ GEMINI_API_KEY not found in environment variables.")
genai.configure(api_key=GEMINI_API_KEY)

# ---------------- Streamlit Page ----------------
st.set_page_config(page_title="Self-Service BI", layout="wide")
st.title("📊 Self-Service BI Dashboard")

# ---------------- SQLite Connection ----------------
conn = sqlite3.connect(":memory:")

# ---------------- Initialize Managers ----------------
data_manager = DataManager(conn)
token_manager = Token_Manager(max_tokens=5000)
schema_manager = SchemaManager(conn)
sql_manager = SQLManager(conn, token_manager)
report_manager = ReportManager()

# ---------------- Session State ----------------
if "history" not in st.session_state:
    st.session_state.history = []

if "max_date" not in st.session_state:
    st.session_state.max_date = None

# ---------------- Step 0: Reset Session ----------------
st.sidebar.header("⚙️ Session Controls")
if st.sidebar.button("Reset Tokens & Session"):
    st.session_state.history = []
    st.session_state.max_date = None
    token_manager.reset_tokens()
    st.experimental_rerun()

# ---------------- Step 1: Upload Data ----------------
st.header("1️⃣ Upload Data")
uploaded_files = st.file_uploader(
    "Upload CSV, Excel, JSON, or SQLite DB files",
    accept_multiple_files=True
)
if uploaded_files:
    st.session_state.max_date = data_manager.upload_files(uploaded_files)

# ---------------- Step 2: Ask a Question ----------------
st.header("2️⃣ Ask a Question")
user_question = st.text_input("Enter your question about the data:")

if st.button("Execute Question") and user_question:
    schema_text = schema_manager.detect_schema()
    df, report_data = sql_manager.text_to_sql(
        user_question,
        schema_text,
        dataset_max_date=st.session_state.max_date
    )

    if report_data:
        st.session_state.history.append({
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "question": user_question,
            "df": df,
            "charts": report_data.get("charts", []),
            "summary": report_data.get("summary", ""),
            "tokens": report_data.get("tokens", {})
        })

        # Display token usage
        st.subheader("🔑 Token Usage")
        st.table(pd.DataFrame([report_data["tokens"]]))

# ---------------- Step 3: Session History ----------------
st.header("3️⃣ Session History")
if st.session_state.history:
    history_df = pd.DataFrame([
        {"Time": h["timestamp"], "Question": h["question"]}
        for h in st.session_state.history
    ])
    st.table(history_df)

# ---------------- Step 4: Download Reports ----------------
st.header("4️⃣ Download Reports")
download_option = st.radio("Download:", ["Latest Query", "All History"])

# === Latest ===
if download_option == "Latest Query" and st.session_state.history:
    last_item = st.session_state.history[-1]

    # CSV
    csv_buf = report_manager.generate_csv_report([last_item])
    st.download_button(
        "⬇️ Download CSV (Latest Query)",
        data=csv_buf,
        file_name="latest_query.csv"
    )

    # PDF
    pdf_buf = report_manager.generate_pdf_report([last_item])
    st.download_button(
        "⬇️ Download PDF (Latest Query)",
        data=pdf_buf,
        file_name="latest_query.pdf"
    )

# === All History ===
elif download_option == "All History" and st.session_state.history:
    # CSV
    csv_buf = report_manager.generate_csv_report(st.session_state.history)
    st.download_button(
        "⬇️ Download CSV (All History)",
        data=csv_buf,
        file_name="all_history.csv"
    )

    # PDF
    pdf_buf = report_manager.generate_pdf_report(st.session_state.history)
    st.download_button(
        "⬇️ Download PDF (All History)",
        data=pdf_buf,
        file_name="all_history.pdf"
    )
