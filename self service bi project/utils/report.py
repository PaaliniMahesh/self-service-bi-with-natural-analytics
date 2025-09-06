from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image as RLImage, PageBreak
)
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib import colors
from io import BytesIO, StringIO
import pandas as pd
import os

class ReportManager:
    def __init__(self, chart_dir="chart_tmp"):
        self.chart_dir = chart_dir
        os.makedirs(self.chart_dir, exist_ok=True)

    # ---------------- CSV REPORT (All History) ----------------
    def generate_csv_report(self, session_history):
        """
        Generate a full CSV report for all session queries.
        Each entry includes: Question, Results, Token Usage, Summary.
        """
        buf = StringIO()

        for idx, session in enumerate(session_history, 1):
            buf.write(f"🟢 Session {idx}\n")
            buf.write(f"Question: {session.get('question', '')}\n\n")

            # Results
            if session.get("df") is not None and not session["df"].empty:
                buf.write("📊 Top 10 Results:\n")
                session["df"].head(10).to_csv(buf, index=False)
                buf.write("\n")

            # Token usage
            if session.get("tokens"):
                buf.write("🔑 Token Usage:\n")
                pd.DataFrame([session["tokens"]]).to_csv(buf, index=False)
                buf.write("\n")

            # Summary
            if session.get("summary"):
                buf.write("📌 Business Summary:\n")
                buf.write(session["summary"] + "\n\n")

            buf.write("=" * 80 + "\n\n")  # Section separator

        buf.seek(0)
        return buf.getvalue().encode("utf-8")

    # ---------------- PDF REPORT (All History) ----------------
    def generate_pdf_report(self, session_history):
        """
        Generate a full PDF report for all session queries.
        Each entry includes: Question, Top 10 results, Token Table, Charts, Summary.
        """
        buf = BytesIO()
        doc = SimpleDocTemplate(buf, pagesize=letter)
        styles = getSampleStyleSheet()
        elements = []

        for idx, session in enumerate(session_history, 1):
            question = session.get("question", "")
            df = session.get("df", pd.DataFrame())
            tokens = session.get("tokens", {})
            charts = session.get("charts", [])
            summary = session.get("summary", "")

            # Section header
            elements.append(Paragraph(f"{idx}) 🧠 Session Question", styles["Heading1"]))
            elements.append(Spacer(1, 12))

            # Question text
            elements.append(Paragraph("🧠 Question:", styles["Heading2"]))
            elements.append(Paragraph(question, styles["Normal"]))
            elements.append(Spacer(1, 12))

            # Results table
            if df is not None and not df.empty:
                elements.append(Paragraph("📊 Top 10 Results", styles["Heading2"]))
                table_data = [df.columns.tolist()] + df.head(10).values.tolist()
                table = Table(table_data)
                table.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), colors.grey),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
                ]))
                elements.append(table)
                elements.append(Spacer(1, 12))

            # Token usage
            if tokens:
                elements.append(Paragraph("🔑 Token Usage", styles["Heading2"]))
                token_data = [["Input", "Output", "Total", "Remaining"]]
                token_data.append([
                    tokens.get("input", 0),
                    tokens.get("output", 0),
                    tokens.get("total", 0),
                    tokens.get("remaining", 0)
                ])
                token_table = Table(token_data)
                token_table.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), colors.darkblue),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
                ]))
                elements.append(token_table)
                elements.append(Spacer(1, 12))

            # Charts
            if charts:
                elements.append(Paragraph("📈 Charts", styles["Heading2"]))
                for path in charts:
                    if os.path.exists(path):
                        elements.append(RLImage(path, width=400, height=250))
                        elements.append(Spacer(1, 12))

            # Summary
            if summary:
                elements.append(Paragraph("📌 Business Summary", styles["Heading2"]))
                elements.append(Paragraph(summary, styles["Normal"]))

            # Page break between sessions
            if idx != len(session_history):
                elements.append(PageBreak())

        doc.build(elements)
        buf.seek(0)
        return buf
