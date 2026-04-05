import os
import json
import re
from io import BytesIO
from datetime import datetime

import streamlit as st
from dotenv import load_dotenv
from openai import OpenAI
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.lib.utils import simpleSplit

load_dotenv()

# =========================
# CONFIG
# =========================
api_key = os.getenv("ZENMUX_API_KEY")

client = OpenAI(
    base_url="https://zenmux.ai/api/v1",
    api_key=api_key,
)

MODEL_NAME = "sapiens-ai/agnes-1.5-pro"

# =========================
# PAGE CONFIG
# =========================
st.set_page_config(
    page_title="OrderFlow Agent",
    page_icon="📦",
    layout="wide"
)

# =========================
# CSS
# =========================
st.markdown("""
<style>
    .stApp {
        background: linear-gradient(135deg, #f6f8fc 0%, #eef4ff 100%);
    }

    .hero-box {
        background: linear-gradient(135deg, #0f172a 0%, #1d4ed8 55%, #2563eb 100%);
        padding: 30px;
        border-radius: 22px;
        color: white;
        box-shadow: 0 18px 40px rgba(37, 99, 235, 0.20);
        margin-bottom: 22px;
    }

    .hero-heading {
        font-size: 36px;
        font-weight: 800;
        margin-bottom: 8px;
    }

    .hero-sub {
        font-size: 16px;
        opacity: 0.95;
        line-height: 1.6;
    }

    .section-card {
        background: #ffffff;
        color: #0f172a !important;
        padding: 22px;
        border-radius: 18px;
        border: 1px solid #e2e8f0;
        box-shadow: 0 10px 28px rgba(15, 23, 42, 0.06);
        margin-bottom: 18px;
    }

    .card-title {
        font-size: 20px;
        font-weight: 800;
        color: #0f172a;
        margin-bottom: 12px;
    }

    .subtle-text {
        color: #64748b;
        font-size: 14px;
    }

    .feature-list {
        line-height: 1.95;
        color: #0f172a;
        font-size: 15px;
    }

    .success-box {
        background: #ecfdf5;
        border: 1px solid #10b981;
        padding: 16px;
        border-radius: 14px;
        color: #065f46;
        font-weight: 700;
    }

    .warning-box {
        background: #fff7ed;
        border: 1px solid #f59e0b;
        padding: 16px;
        border-radius: 14px;
        color: #9a3412;
        font-weight: 700;
    }

    .info-box {
        background: #eff6ff;
        border: 1px solid #3b82f6;
        padding: 16px;
        border-radius: 14px;
        color: #1e3a8a;
        font-weight: 600;
    }

    .neutral-box {
        background: #f8fafc;
        border: 1px solid #cbd5e1;
        padding: 16px;
        border-radius: 14px;
        color: #0f172a;
        font-weight: 500;
    }

    .metric-card {
        background: #f8fafc;
        padding: 16px;
        border-radius: 14px;
        border: 1px solid #e2e8f0;
        margin-bottom: 12px;
    }

    .metric-label {
        font-size: 13px;
        color: #64748b;
        margin-bottom: 4px;
    }

    .metric-value {
        font-size: 18px;
        font-weight: 800;
        color: #0f172a;
        word-wrap: break-word;
    }

    .small-note {
        color: #64748b;
        font-size: 14px;
        margin-top: 10px;
    }

    .stButton > button {
        background: linear-gradient(135deg, #2563eb 0%, #1d4ed8 100%);
        color: white;
        font-weight: 800;
        border: none;
        border-radius: 12px;
        padding: 0.85rem 1.2rem;
        width: 100%;
        box-shadow: 0 10px 20px rgba(37, 99, 235, 0.20);
    }

    .stButton > button:hover {
        color: white;
        background: linear-gradient(135deg, #1d4ed8 0%, #1e40af 100%);
    }

    div[data-testid="stMetric"] {
        background: white !important;
        border: 1px solid #e2e8f0 !important;
        padding: 16px !important;
        border-radius: 14px !important;
        box-shadow: 0 6px 16px rgba(15, 23, 42, 0.08) !important;
    }

    div[data-testid="stMetric"] label {
        color: #475569 !important;
        font-size: 14px !important;
        font-weight: 700 !important;
    }

    div[data-testid="stMetric"] div {
        color: #0f172a !important;
        font-size: 22px !important;
        font-weight: 800 !important;
    }
</style>
""", unsafe_allow_html=True)

# =========================
# HELPERS
# =========================
def extract_json(text: str):
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                return None
    return None


def clean_text(value):
    if value is None:
        return "Not provided"
    value = str(value).strip()
    return value if value else "Not provided"


def generate_order_id():
    return f"ORD-{datetime.now().strftime('%Y%m%d-%H%M%S')}"


def calculate_priority(parsed_order: dict):
    note = (parsed_order.get("note") or "").lower()
    delivery = (parsed_order.get("delivery_date") or "").lower()
    urgent_keywords = ["urgent", "asap", "immediately", "priority", "rush", "today", "now"]
    if any(k in note for k in urgent_keywords) or any(k in delivery for k in ["today", "asap", "immediately"]):
        return "High Priority"
    return "Normal"


def estimate_eta(parsed_order: dict):
    delivery = (parsed_order.get("delivery_date") or "").lower()
    days = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]

    if "today" in delivery:
        return "Same-day delivery"
    if "tomorrow" in delivery:
        return "Expected in 24 hours"
    if any(day in delivery for day in days):
        return f"Scheduled delivery: {parsed_order.get('delivery_date')}"
    if delivery:
        return f"Scheduled as requested: {parsed_order.get('delivery_date')}"
    return "Standard delivery window"


def get_completeness_score(parsed_order: dict):
    missing = parsed_order.get("missing_fields", [])
    score = 10 - (len(missing) * 3)
    return max(score, 1)


def call_model(system_prompt: str, user_prompt: str, temperature: float = 0):
    response = client.chat.completions.create(
        model=MODEL_NAME,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=temperature
    )
    return response.choices[0].message.content.strip()


def call_agnes_for_extraction(order_text: str):
    system_prompt = """
You are an order extraction agent for field sales operations.

Your job is to convert messy customer order text into structured JSON.

Return ONLY valid JSON with these keys:
shop_name
product_name
quantity
delivery_date
note
missing_fields

Rules:
- If a field is not present, set it to null.
- quantity must be a number if present.
- missing_fields must contain any missing required fields from:
  ["shop_name", "product_name", "quantity"]
- Do not include markdown.
- Do not include explanations.
"""
    return call_model(system_prompt, order_text, temperature=0)


def get_confidence_report(parsed_order: dict):
    prompt = f"""
You are reviewing an extracted sales order.

Here is the extracted JSON:
{json.dumps(parsed_order, indent=2)}

Rate how confident you are that this extraction is correct on a scale of 1 to 10.
Also give a one-line reason.

Return ONLY plain text in this format:
Confidence Score: <number>
Reason: <one short sentence>
"""
    return call_model("You are a careful order validation assistant.", prompt, temperature=0)


def get_follow_up_question(missing_fields):
    prompt = f"""
The sales order is incomplete.

Missing fields: {missing_fields}

Ask the user one clear and natural follow-up question to collect the missing details.
Do not return JSON.
Do not return bullet points.
Return only the question.
"""
    return call_model("You are a helpful sales assistant agent.", prompt, temperature=0.3)


def get_business_summary(parsed_order: dict):
    prompt = f"""
Create one short professional business sentence summarizing this sales order.

Order JSON:
{json.dumps(parsed_order, indent=2)}

Rules:
- Keep it concise.
- Do not mention JSON.
- If some fields are missing, mention that the order is incomplete.
- Return only one sentence.
"""
    return call_model("You are a business operations assistant.", prompt, temperature=0.2)


def get_validation_report(parsed_order: dict):
    prompt = f"""
Check if this sales order has any logical or operational issues.

Order:
{json.dumps(parsed_order, indent=2)}

Look for:
- invalid quantity
- ambiguous product naming
- missing important information
- vague delivery details
- anything operationally risky

Return ONLY plain text in this format:
Valid: Yes/No
Issue: <short explanation>
"""
    return call_model("You are an operations validation assistant.", prompt, temperature=0)


def get_improvement_suggestion(parsed_order: dict):
    prompt = f"""
Based on this order:
{json.dumps(parsed_order, indent=2)}

Give one practical suggestion to improve order clarity or execution readiness.
Return only one short sentence.
"""
    return call_model("You are an experienced warehouse operations manager.", prompt, temperature=0.2)


def get_warehouse_command(parsed_order: dict):
    prompt = f"""
Convert this structured order into one short actionable warehouse instruction.

Order:
{json.dumps(parsed_order, indent=2)}

Return only one operational sentence.
"""
    return call_model("You are a warehouse dispatch assistant.", prompt, temperature=0.1)


def get_risk_report(parsed_order: dict):
    prompt = f"""
Identify operational risk for this order.

Order:
{json.dumps(parsed_order, indent=2)}

Return ONLY plain text in this format:
Risk Level: Low/Medium/High
Reason: <short explanation>
"""
    return call_model("You are an order risk assessment assistant.", prompt, temperature=0)


def build_invoice_pdf(order_id, parsed, priority, eta, business_summary, warehouse_command):
    buffer = BytesIO()
    p = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4

    y = height - 50

    def draw_text(text, x, y_pos, font="Helvetica", size=11):
        p.setFont(font, size)
        p.drawString(x, y_pos, text)

    def draw_wrapped(text, x, y_pos, max_width, font="Helvetica", size=11, leading=15):
        p.setFont(font, size)
        lines = simpleSplit(text, font, size, max_width)
        for line in lines:
            p.drawString(x, y_pos, line)
            y_pos -= leading
        return y_pos

    # Header
    p.setFont("Helvetica-Bold", 20)
    p.drawString(50, y, "OrderFlow Agent Invoice")
    y -= 28

    draw_text(f"Generated On: {datetime.now().strftime('%d %b %Y, %I:%M %p')}", 50, y, size=10)
    y -= 30

    # Order Meta
    p.setFont("Helvetica-Bold", 13)
    p.drawString(50, y, "Order Details")
    y -= 20

    details = [
        ("Order ID", order_id),
        ("Shop Name", clean_text(parsed.get("shop_name"))),
        ("Product Name", clean_text(parsed.get("product_name"))),
        ("Quantity", clean_text(parsed.get("quantity"))),
        ("Delivery Date", clean_text(parsed.get("delivery_date"))),
        ("Priority", priority),
        ("ETA", eta),
        ("Note", clean_text(parsed.get("note"))),
    ]

    for label, value in details:
        draw_text(f"{label}:", 50, y, font="Helvetica-Bold", size=11)
        draw_text(str(value), 170, y, size=11)
        y -= 18

    y -= 10
    p.setFont("Helvetica-Bold", 13)
    p.drawString(50, y, "Business Summary")
    y -= 18
    y = draw_wrapped(business_summary, 50, y, 480)
    y -= 10

    p.setFont("Helvetica-Bold", 13)
    p.drawString(50, y, "Warehouse Command")
    y -= 18
    y = draw_wrapped(warehouse_command, 50, y, 480)

    y -= 24
    p.setFont("Helvetica-Bold", 13)
    p.drawString(50, y, "Status")
    y -= 18
    draw_text("Ready for warehouse", 50, y, size=11)

    p.showPage()
    p.save()
    buffer.seek(0)
    return buffer.getvalue()


# =========================
# HEADER
# =========================
st.markdown("""
<div class="hero-box">
    <div class="hero-heading">📦 OrderFlow Agent</div>
    <div class="hero-sub">
        A sales operations agent powered by Agnes-1.5-Pro that transforms messy field orders
        into validated, warehouse-ready actions with downloadable invoice output.
    </div>
</div>
""", unsafe_allow_html=True)

if not api_key:
    st.error("ZENMUX_API_KEY not found in .env file")
    st.stop()

if "demo_input" not in st.session_state:
    st.session_state["demo_input"] = ""

# =========================
# TOP LAYOUT
# =========================
left_col, right_col = st.columns([1.05, 0.95], gap="large")

with left_col:
    st.markdown('<div class="section-card">', unsafe_allow_html=True)
    st.markdown('<div class="card-title">📝 Enter Sales Order</div>', unsafe_allow_html=True)

    user_input = st.text_area(
        "Customer order message",
        value=st.session_state["demo_input"],
        placeholder="Example: Send 25 cement bags to Sri Lakshmi Stores for tomorrow delivery, urgent",
        height=220,
        label_visibility="collapsed"
    )

    st.markdown("#### Quick Demo Inputs")
    d1, d2, d3 = st.columns(3)

    if d1.button("Demo 1"):
        st.session_state["demo_input"] = "Send 20 steel rods to Kumar Traders for tomorrow delivery"
        st.rerun()

    if d2.button("Demo 2"):
        st.session_state["demo_input"] = "Book 100 cement bags for Balaji Stores urgent for Monday morning"
        st.rerun()

    if d3.button("Demo 3"):
        st.session_state["demo_input"] = "Send order to Ganesh Hardwares tomorrow"
        st.rerun()

    process = st.button("🚀 Process Order")

    st.markdown('<div class="small-note">Use the demo buttons for a clean live presentation flow.</div>', unsafe_allow_html=True)
    st.markdown('</div>', unsafe_allow_html=True)

with right_col:
    st.markdown('<div class="section-card">', unsafe_allow_html=True)
    st.markdown('<div class="card-title">⚙️ What This Agent Does</div>', unsafe_allow_html=True)
    st.markdown("""
    <div class="feature-list">
    ✔ Extracts structured order fields from messy text<br>
    ✔ Detects missing required information automatically<br>
    ✔ Asks intelligent follow-up questions when needed<br>
    ✔ Validates order quality and identifies operational risk<br>
    ✔ Produces business summaries and warehouse commands<br>
    ✔ Generates a downloadable invoice for completed orders
    </div>
    """, unsafe_allow_html=True)
    st.markdown('</div>', unsafe_allow_html=True)

# =========================
# MAIN PROCESS
# =========================
if process:
    if not user_input.strip():
        st.warning("Please enter an order message.")
    else:
        try:
            with st.spinner("Agnes is processing the order..."):
                raw_output = call_agnes_for_extraction(user_input)

            parsed = extract_json(raw_output)

            if not parsed:
                st.error("Could not parse the model output as JSON.")
                st.code(raw_output, language="json")
            else:
                missing = parsed.get("missing_fields", [])
                priority = calculate_priority(parsed)
                eta = estimate_eta(parsed)
                completeness_score = get_completeness_score(parsed)

                with st.spinner("Generating reasoning layers..."):
                    confidence_text = get_confidence_report(parsed)
                    business_summary = get_business_summary(parsed)
                    validation_text = get_validation_report(parsed)
                    suggestion_text = get_improvement_suggestion(parsed)
                    warehouse_command = get_warehouse_command(parsed)
                    risk_text = get_risk_report(parsed)

                m1, m2, m3 = st.columns(3)
                with m1:
                    st.metric("Completeness Score", f"{completeness_score}/10")
                with m2:
                    st.metric("Priority", priority)
                with m3:
                    st.metric("ETA", eta)

                left, right = st.columns([1, 1], gap="large")

                with left:
                    st.markdown('<div class="section-card">', unsafe_allow_html=True)
                    st.markdown('<div class="card-title">📊 Structured Order</div>', unsafe_allow_html=True)
                    st.json(parsed)

                    st.markdown('<div class="card-title" style="margin-top:18px;">🧠 Confidence Review</div>', unsafe_allow_html=True)
                    st.markdown(f'<div class="info-box">{confidence_text}</div>', unsafe_allow_html=True)

                    st.markdown('<div class="card-title" style="margin-top:18px;">📝 Business Summary</div>', unsafe_allow_html=True)
                    st.markdown(f'<div class="neutral-box">{business_summary}</div>', unsafe_allow_html=True)

                    st.markdown('<div class="card-title" style="margin-top:18px;">✅ Validation Check</div>', unsafe_allow_html=True)
                    st.markdown(f'<div class="neutral-box">{validation_text}</div>', unsafe_allow_html=True)

                    st.markdown('</div>', unsafe_allow_html=True)

                with right:
                    st.markdown('<div class="section-card">', unsafe_allow_html=True)
                    st.markdown('<div class="card-title">📦 Order Decision</div>', unsafe_allow_html=True)

                    if missing:
                        st.markdown(
                            f'<div class="warning-box">⚠ Missing required fields: {", ".join(missing)}</div>',
                            unsafe_allow_html=True
                        )

                        with st.spinner("Generating follow-up question..."):
                            follow_up_question = get_follow_up_question(missing)

                        st.markdown(
                            f'<div class="info-box" style="margin-top:12px;">🤖 Agent asks: {follow_up_question}</div>',
                            unsafe_allow_html=True
                        )
                    else:
                        order_id = generate_order_id()

                        st.markdown(
                            '<div class="success-box">✅ Order sent to warehouse system (simulated)</div>',
                            unsafe_allow_html=True
                        )

                        c1, c2 = st.columns(2)
                        with c1:
                            fields_left = [
                                ("Order ID", order_id),
                                ("Shop Name", clean_text(parsed.get("shop_name"))),
                                ("Product Name", clean_text(parsed.get("product_name"))),
                                ("Priority", priority),
                            ]
                            for label, value in fields_left:
                                st.markdown(f"""
                                <div class="metric-card">
                                    <div class="metric-label">{label}</div>
                                    <div class="metric-value">{value}</div>
                                </div>
                                """, unsafe_allow_html=True)

                        with c2:
                            fields_right = [
                                ("Quantity", clean_text(parsed.get("quantity"))),
                                ("Delivery Date", clean_text(parsed.get("delivery_date"))),
                                ("ETA", eta),
                                ("Note", clean_text(parsed.get("note"))),
                            ]
                            for label, value in fields_right:
                                st.markdown(f"""
                                <div class="metric-card">
                                    <div class="metric-label">{label}</div>
                                    <div class="metric-value">{value}</div>
                                </div>
                                """, unsafe_allow_html=True)

                        st.markdown('<div class="card-title" style="margin-top:18px;">🏭 Warehouse Command</div>', unsafe_allow_html=True)
                        st.markdown(f'<div class="info-box">{warehouse_command}</div>', unsafe_allow_html=True)

                        st.markdown('<div class="card-title" style="margin-top:18px;">⚠ Risk Assessment</div>', unsafe_allow_html=True)
                        st.markdown(f'<div class="neutral-box">{risk_text}</div>', unsafe_allow_html=True)

                        st.markdown('<div class="card-title" style="margin-top:18px;">💡 Improvement Suggestion</div>', unsafe_allow_html=True)
                        st.markdown(f'<div class="neutral-box">{suggestion_text}</div>', unsafe_allow_html=True)

                        pdf_bytes = build_invoice_pdf(
                            order_id=order_id,
                            parsed=parsed,
                            priority=priority,
                            eta=eta,
                            business_summary=business_summary,
                            warehouse_command=warehouse_command
                        )

                        st.download_button(
                            label="📄 Download Invoice PDF",
                            data=pdf_bytes,
                            file_name=f"{order_id}_invoice.pdf",
                            mime="application/pdf"
                        )

                    st.markdown('</div>', unsafe_allow_html=True)

                with st.expander("View Raw Model Output"):
                    st.code(raw_output, language="json")

        except Exception as e:
            st.error(f"An error occurred: {str(e)}")