📊 Self-Service BI with Natural Language to SQL

This project is an AI-powered self-service BI assistant that allows users to upload data, ask questions in plain English, and get SQL queries, data visualizations, and automated reports — all powered by Google Generative AI (Gemini) and Streamlit.

🚀 Features

📥 Upload CSV, Excel, JSON, or SQLite files

💬 Ask questions using natural language (e.g., "Show top 5 products by sales")

🧠 AI generates optimized SQL queries from your question

📈 Automatically visualizes results using charts

📝 Generates downloadable PDF and CSV reports

🔐 User login, session history & token management

🛠️ Tech Stack

Frontend: Streamlit

AI Model: Google Generative AI (Gemini)

Backend: SQLite

Visualization: Matplotlib, Plotly

Reports: ReportLab, Pandas

Other: dotenv, datetime, io, tempfile

📦 Installation

Clone the repository

git clone https://github.com/your-username/self-service-bi.git
cd self-service-bi


Install dependencies

pip install -r requirements.txt


Set up your .env

GEMINI_API_KEY=your_google_genai_api_key_here


Run the app

streamlit run app.py

📁 Project Structure
├── app.py                  # Main Streamlit app
├── data/                   # Data upload & handling
├── schema.py               # Schema extraction logic
├── sq.py                   # SQL generation logic
├── r.py                    # Report generation (PDF/CSV)
├── t.py                    # Token manager
├── requirements.txt
├── README.md
