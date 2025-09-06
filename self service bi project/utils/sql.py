# sql_manager.py
import re
import os
import pandas as pd
import sqlite3
import streamlit as st
import plotly.express as px
import google.generativeai as genai
from io import BytesIO
import matplotlib.pyplot as plt
from utils.token import Token_Manager  # Import token manager saved as t.py

class SQLManager:
    def __init__(self, conn, token_manager: Token_Manager, gemini_model="gemini-1.5-flash"):
        self.conn = conn
        self.model = genai.GenerativeModel(gemini_model)
        self.chart_dir = "chart_tmp"
        os.makedirs(self.chart_dir, exist_ok=True)
        self.token_manager = token_manager  # Link with Token Manager

    # --------- SQL CLEANUP ----------
    @staticmethod
    def extract_sql(text: str) -> str:
        text = re.sub(r"^```(sql)?", "", text.strip(), flags=re.IGNORECASE)
        text = re.sub(r"```$", "", text.strip(), flags=re.IGNORECASE)
        return text.strip() or "Unknown"

    # --------- PROMPT ---------------
    def build_prompt(self, question: str, schema: str, dataset_max_date) -> str:
        today = dataset_max_date.strftime("%Y-%m-%d") if dataset_max_date else "Unknown"
        return f"""
You are a highly accurate SQL expert assistant for a Self-Service BI system.

Your task is to convert user questions in plain English into valid, executable SQLite SQL queries.

Database Type: SQLite  
Dataset Max Date: {today}

Schema:
{schema}

Rules:
1. Use only listed tables/columns.
2. Don’t invent columns/tables.
3. If no answer possible, reply exactly: Unknown
4. Use best matches for similar column names (like "email id" ≈ "user_email").
5. Format dates as 'YYYY-MM-DD'.
6. Output only the SQL query, no markdown, no explanation.

User Question:
{question}

SQL Output:
"""

    # --------- MAIN FUNCTION ---------------
    def text_to_sql(self, question: str, schema: str, dataset_max_date=None):
        df, report_data = None, {}

        # Build prompt & track input tokens
        prompt = self.build_prompt(question, schema, dataset_max_date)
        self.token_manager.add_input(len(prompt))

        response = self.model.generate_content(prompt)
        sql = self.extract_sql(response.text or "Unknown")

        # Track output tokens
        self.token_manager.add_output(len(sql))

        if sql.strip().lower() == "unknown":
            st.warning("⚠️ The question couldn't be answered using the provided data.")
            return None, None

        try:
            df = pd.read_sql_query(sql, self.conn)
            if df.empty:
                st.info("✅ Query executed, but no matching data found.")
                return df, None

            st.success("✅ Query executed successfully:")
            st.dataframe(df)

            # Generate charts + summary
            chart_paths = self.generate_charts(df)
            summary_text = self.generate_business_summary(df)

            st.subheader("📈 Business Summary")
            st.write(summary_text)

            # Prepare report data
            report_data = {
                "question": question,
                "sql": sql,
                "df": df,
                "charts": chart_paths,
                "summary": summary_text,
                "tokens": self.token_manager.get_usage()
            }

        except Exception as e:
            st.error(f"❌ SQL Execution Error: {e}")

        return df, report_data

    # --------- CHART GENERATOR ---------------
    def generate_charts(self, df):
        st.subheader("📊 Auto Charts")
        chart_paths = []
        num_cols = df.select_dtypes(include='number').columns.tolist()
        cat_cols = df.select_dtypes(include='object').columns.tolist()

        def save_matplotlib_chart(x, y=None, chart_type="line", title="Chart"):
            buf = BytesIO()
            plt.figure(figsize=(6, 4))
            if chart_type == "line":
                plt.plot(x, y, marker="o")
            elif chart_type == "bar":
                plt.bar(x, y)
            elif chart_type == "hist":
                plt.hist(x, bins=10)
            plt.title(title)
            plt.tight_layout()
            plt.savefig(buf, format="png")
            plt.close()
            buf.seek(0)
            path = os.path.join(self.chart_dir, f"{title.replace(' ','_')}.png")
            with open(path, "wb") as f:
                f.write(buf.read())
            return path

        # Numeric only
        if len(num_cols) == 1 and not cat_cols:
            fig = px.histogram(df, x=num_cols[0], title=f"Distribution of {num_cols[0]}")
            st.plotly_chart(fig, use_container_width=True)
            chart_paths.append(save_matplotlib_chart(df[num_cols[0]], chart_type="hist", title=num_cols[0]))

        # Categorical only
        elif len(cat_cols) == 1 and not num_cols:
            counts = df[cat_cols[0]].value_counts()
            fig = px.bar(x=counts.index, y=counts.values, title=f"{cat_cols[0]} Distribution")
            st.plotly_chart(fig, use_container_width=True)
            chart_paths.append(save_matplotlib_chart(counts.index, counts.values, chart_type="bar", title=cat_cols[0]))

        # Categorical vs Numeric
        elif len(cat_cols) >= 1 and len(num_cols) >= 1:
            fig = px.bar(df, x=cat_cols[0], y=num_cols[0], title=f"{num_cols[0]} by {cat_cols[0]}")
            st.plotly_chart(fig, use_container_width=True)
            grouped = df.groupby(cat_cols[0])[num_cols[0]].sum()
            chart_paths.append(save_matplotlib_chart(grouped.index, grouped.values, chart_type="bar", title=f"{num_cols[0]} by {cat_cols[0]}"))

        # Numeric vs Numeric
        elif len(num_cols) >= 2:
            fig = px.scatter(df, x=num_cols[0], y=num_cols[1], title="Numeric vs Numeric")
            st.plotly_chart(fig, use_container_width=True)
            chart_paths.append(save_matplotlib_chart(df[num_cols[0]], df[num_cols[1]], chart_type="line", title="Numeric vs Numeric"))

        return chart_paths

    # --------- BUSINESS SUMMARY ---------------
    def generate_business_summary(self, df):
        try:
            sample_rows = df.head(10).astype(str).to_dict(orient='records')
            sample_text = "\n".join([", ".join([f"{k}: {v}" for k, v in row.items()]) for row in sample_rows])
            prompt = f"As a business analyst, summarize this SQL result in 2 concise sentences:\n{sample_text}"
            summary = self.model.generate_content(prompt)
            return summary.text.strip() if summary and summary.text else "Summary not available."
        except Exception as e:
            return f"Unable to generate summary: {e}"
