"""
Streamlit Dashboard for Transaction Anomaly Detection
Queries the star-schema SQL database and visualizes fraud trends for Ops Teams.
"""
import sqlite3
import pandas as pd
import streamlit as st


@st.cache_data
def load_data():
    conn = sqlite3.connect("fraud_audit.db")
    query = """
        SELECT
            f.txn_id AS ID,
            s.status_name AS Status,
            f.latency_ms AS Latency,
            f.risk_level AS Risk_Level,
            f.event_ts AS Timestamp
        FROM fact_transactions f
        JOIN dim_status s ON f.status_key = s.status_key
    """
    df = pd.read_sql_query(query, conn)
    conn.close()
    return df


st.set_page_config(page_title="Ops Dashboard: Fraud Detection", layout="wide")
st.title("Transaction Anomaly & Risk Dashboard")

try:
    df = load_data()

    total_txns = len(df)
    critical_txns = len(df[df["Risk_Level"] == "CRITICAL"])
    health_pct = ((total_txns - critical_txns) / total_txns) * 100 if total_txns > 0 else 0

    col1, col2, col3 = st.columns(3)
    col1.metric("Total Processed Logs", f"{total_txns:,}")
    col2.metric("Critical Anomalies Blocked", f"{critical_txns:,}")
    col3.metric("System Health", f"{health_pct:.2f}%")

    st.divider()

    st.subheader("Fraud Trend: Risk Level Distribution")
    risk_counts = df["Risk_Level"].value_counts()
    st.bar_chart(risk_counts)

    st.divider()

    st.subheader("Ops Team Audit Log")
    st.write("Previewing top 100 critical transactions:")
    critical_df = df[df["Risk_Level"] == "CRITICAL"]
    st.dataframe(critical_df.head(100), use_container_width=True)

    csv = df.to_csv(index=False).encode("utf-8")
    st.download_button(
        label="Download Full Audit CSV",
        data=csv,
        file_name="enterprise_audit_report.csv",
        mime="text/csv",
    )

except Exception as e:
    st.error(f"Database Error: {e}. Please ensure you run src/pipeline.py first to generate fraud_audit.db")