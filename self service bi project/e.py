# evaluate_app.py
import os
import sqlite3
import pandas as pd
import streamlit as st
from dotenv import load_dotenv
import google.generativeai as genai

# your project utils (these should match your repo)
from utils.schema import SchemaManager
from utils.sql import SQLManager
from utils.token import Token_Manager

# text metrics
from nltk.translate.bleu_score import sentence_bleu, SmoothingFunction
from rouge_score import rouge_scorer

# ----------------- Setup -----------------
st.set_page_config(page_title="🧪 LLM SQL Evaluation", layout="wide")
st.title("🧪 LLM SQL Evaluation Dashboard")

# load env and configure Gemini (make sure GEMINI_API_KEY is in .env)
load_dotenv()
gem_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
if not gem_key:
    st.error("GEMINI_API_KEY not set in environment. Put it in .env or export it.")
else:
    try:
        genai.configure(api_key=gem_key)
    except Exception as e:
        st.warning(f"Warning configuring Gemini: {e}")

# ----------------- Helpers -----------------
def normalize_sql(sql: str) -> str:
    if not sql:
        return ""
    return " ".join(sql.strip().lower().replace(";", "").split())

def frames_equal(df1, df2) -> bool:
    """compare two dataframes ignoring index and row order"""
    if df1 is None or df2 is None:
        return False
    try:
        a = df1.reset_index(drop=True).sort_index(axis=1)
        b = df2.reset_index(drop=True).sort_index(axis=1)
        # try sorting rows too when possible
        try:
            a = a.sort_values(list(a.columns)).reset_index(drop=True)
            b = b.sort_values(list(b.columns)).reset_index(drop=True)
        except Exception:
            pass
        return a.equals(b)
    except Exception:
        return False

def compute_bleu(pred_sql: str, ref_sql: str):
    """Compute sentence BLEU (smoothed)."""
    try:
        smooth = SmoothingFunction().method1
        return sentence_bleu([ref_sql.split()], pred_sql.split(), smoothing_function=smooth)
    except Exception:
        return 0.0

def compute_rouge_l(pred_sql: str, ref_sql: str):
    """Compute ROUGE-L fmeasure using rouge_score."""
    try:
        scorer = rouge_scorer.RougeScorer(['rougeL'], use_stemmer=True)
        score = scorer.score(ref_sql, pred_sql)  # (reference, prediction)
        return score['rougeL'].fmeasure
    except Exception:
        return 0.0

# ----------------- UI: Upload dataset -----------------
st.header("1️⃣ Upload dataset (CSV)")
data_file = st.file_uploader("Upload CSV dataset (this will be loaded into a temporary SQLite DB)", type=["csv"])

if not data_file:
    st.info("Upload your dataset CSV to begin. After upload you can ask single questions or run batch evaluation.")
    st.stop()

# read dataset and load into sqlite (in-memory)
df = pd.read_csv(data_file)
conn = sqlite3.connect(":memory:")
table_name = "uploaded_table"
df.to_sql(table_name, conn, index=False, if_exists="replace")
st.success(f"Loaded dataset into temp DB as table `{table_name}` ({df.shape[0]} rows × {df.shape[1]} cols)")
st.dataframe(df.head(10))

# initialize managers
token_manager = Token_Manager(max_tokens=5000)
schema_manager = SchemaManager(conn)
sql_manager = SQLManager(conn, token_manager)

# detect schema string (used in prompts)
schema_text = schema_manager.detect_schema()
st.markdown("**Detected schema (used for prompting LLM):**")
st.code(schema_text)

# ----------------- Interaction mode tabs -----------------
tab1, tab2 = st.tabs(["Interactive (single question)", "Batch evaluation (CSV)"])

# ----------------- Tab 1: Interactive -----------------
with tab1:
    st.header("Ask one question")
    q_input = st.text_area("Enter a single natural-language question (one question)", height=120)

    # optional expected SQL to get BLEU/ROUGE for this single example
    expected_sql_input = st.text_area("Optional: expected SQL (if you want BLEU/ROUGE/sql-match)", height=80,
                                     placeholder="Paste expected SQL here (optional)")

    if st.button("Generate SQL & Evaluate (single)"):
        if not q_input.strip():
            st.warning("Please type a question.")
        else:
            with st.spinner("Generating SQL with the LLM..."):
                df_pred, report = sql_manager.text_to_sql(q_input, schema_text)
                # SQLManager returns report with key "sql" (or returns None)
                predicted_sql = ""
                if report:
                    # support different keys if present
                    predicted_sql = report.get("sql") or report.get("predicted_sql") or report.get("sql_query") or ""
                # fallback: if report is None and df_pred is None then generated SQL not available
                if not predicted_sql:
                    st.error("LLM did not return SQL (or returned 'Unknown').")
                else:
                    st.subheader("Generated SQL")
                    st.code(predicted_sql, language="sql")

                    # try executing the SQL
                    exec_success = False
                    result_df = None
                    try:
                        result_df = pd.read_sql_query(predicted_sql, conn)
                        exec_success = True
                    except Exception as e:
                        st.error(f"SQL execution failed: {e}")

                    if exec_success and result_df is not None:
                        st.success("Execution success — showing top 10 rows")
                        st.dataframe(result_df.head(10))

                    # compute scores if expected SQL provided
                    if expected_sql_input and expected_sql_input.strip():
                        ref = normalize_sql(expected_sql_input)
                        pred = normalize_sql(predicted_sql)
                        sql_match = int(ref == pred)
                        bleu = compute_bleu(pred, ref)
                        rouge_l = compute_rouge_l(pred, ref)

                        st.subheader("Scores (vs provided expected_sql)")
                        st.write(f"- SQL exact match: {'✅' if sql_match else '❌'}")
                        st.write(f"- BLEU: {bleu:.4f}")
                        st.write(f"- ROUGE-L: {rouge_l:.4f}")
                    else:
                        st.info("No expected_sql provided — only execution success/failed is available.")

# ----------------- Tab 2: Batch evaluation -----------------
with tab2:
    st.header("Batch evaluation")
    st.write("Upload a CSV with a `question` column and optionally an `expected_sql` column.")
    eval_file = st.file_uploader("Upload evaluation CSV", type=["csv"], key="eval_csv")

    if eval_file:
        eval_df = pd.read_csv(eval_file)
        # normalize lowercase headers for convenience
        eval_df.columns = [c.strip() for c in eval_df.columns]

        if 'question' not in [c.lower() for c in eval_df.columns]:
            st.error("Evaluation CSV must have a 'question' column (case-insensitive).")
        else:
            # normalize to exact names
            eval_df.rename(columns={c: c.strip() for c in eval_df.columns}, inplace=True)
            st.success(f"Loaded {len(eval_df)} evaluation rows")
            st.dataframe(eval_df.head(10))

            if st.button("🚀 Run batch evaluation"):
                results = []
                n = len(eval_df)
                progress = st.progress(0)
                for i, row in eval_df.iterrows():
                    question_col = None
                    # find question column case-insensitive
                    for c in eval_df.columns:
                        if c.strip().lower() == "question":
                            question_col = c
                            break
                    q = str(row[question_col])

                    # optional expected_sql column?
                    expected_sql = None
                    for c in eval_df.columns:
                        if c.strip().lower() == "expected_sql":
                            expected_sql = row[c] if pd.notna(row[c]) else None
                            break

                    # generate SQL
                    df_pred, report = sql_manager.text_to_sql(q, schema_text)
                    predicted_sql = ""
                    if report:
                        predicted_sql = report.get("sql") or report.get("predicted_sql") or report.get("sql_query") or ""

                    # run expected SQL (if provided)
                    exp_df = None
                    if expected_sql:
                        try:
                            exp_df = pd.read_sql_query(expected_sql, conn)
                        except Exception:
                            exp_df = None

                    # run predicted SQL
                    pred_df = None
                    try:
                        if predicted_sql:
                            pred_df = pd.read_sql_query(predicted_sql, conn)
                    except Exception:
                        pred_df = None

                    # compute metrics
                    sql_match = None
                    bleu = None
                    rouge_l = None
                    exec_match = None

                    if expected_sql:
                        ref = normalize_sql(expected_sql)
                        pred = normalize_sql(predicted_sql)
                        sql_match = int(ref == pred)
                        bleu = compute_bleu(pred, ref)
                        rouge_l = compute_rouge_l(pred, ref)
                        # execution match if both queries executed
                        if (exp_df is not None) and (pred_df is not None):
                            exec_match = int(frames_equal(exp_df, pred_df))
                        else:
                            exec_match = 0
                    else:
                        # no expected_sql: exec success is our main signal
                        exec_match = 1 if pred_df is not None and not pred_df.empty else 0

                    status = "success" if (pred_df is not None and not pred_df.empty) else ("empty" if pred_df is not None else "error")

                    results.append({
                        "question": q,
                        "expected_sql": expected_sql if expected_sql else "",
                        "predicted_sql": predicted_sql,
                        "sql_match": sql_match,
                        "bleu": bleu,
                        "rouge_l": rouge_l,
                        "exec_match": exec_match,
                        "status": status
                    })

                    progress.progress((i + 1) / n)

                # create results frame for display
                out_df = pd.DataFrame(results)

                # aggregated metrics (only where expected_sql provided)
                mask_has_expected = out_df["expected_sql"].astype(bool)
                sql_acc = out_df.loc[mask_has_expected, "sql_match"].dropna().mean() if mask_has_expected.any() else None
                exec_acc = out_df["exec_match"].mean()
                avg_bleu = out_df.loc[mask_has_expected, "bleu"].dropna().mean() if mask_has_expected.any() else None
                avg_rouge = out_df.loc[mask_has_expected, "rouge_l"].dropna().mean() if mask_has_expected.any() else None

                # display metrics
                st.subheader("Aggregate Metrics")
                if sql_acc is not None:
                    st.write(f"- SQL Exact Match Accuracy: **{sql_acc:.4f}**")
                else:
                    st.write("- SQL Exact Match Accuracy: **N/A** (no expected_sql provided)")
                st.write(f"- Execution Accuracy (success rate): **{exec_acc:.4f}**")
                if avg_bleu is not None:
                    st.write(f"- Average BLEU: **{avg_bleu:.4f}**")
                    st.write(f"- Average ROUGE-L: **{avg_rouge:.4f}**")
                # print summary to console too
                print("📊 LLM Evaluation Results")
                print("=" * 40)
                print(f"SQL Exact Match Accuracy   : {sql_acc if sql_acc is not None else 'N/A'}")
                print(f"Execution Result Accuracy  : {exec_acc:.4f}")
                print(f"BLEU Score                 : {avg_bleu if avg_bleu is not None else 'N/A'}")
                print(f"ROUGE-L Score              : {avg_rouge if avg_rouge is not None else 'N/A'}")

                # show detailed table and allow download
                st.subheader("Per-example Results")
                st.dataframe(out_df, use_container_width=True)
                csv = out_df.to_csv(index=False).encode("utf-8")
                st.download_button("⬇️ Download results CSV", csv, "llm_eval_results.csv", "text/csv")
