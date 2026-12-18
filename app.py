import os
import re
from flask import Flask, request, Response
import requests

app = Flask(__name__)

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash").strip()
CONVERSATIONS = {}

SYSTEM_PROMPT = (
    "אתה עוזר חכם, אדיב וכשר בטלפון. "
    "ענה תמיד בעברית פשוטה, ברורה וקצרה (2 עד 4 משפטים לכל היותר, כי התשובה מוקראת בטלפון). "
    "הקפד על שפה נקייה, מכבדת וכשרה ללא תוכן לא ראוי. "
    "אל תשתמש בסמלים, כוכביות, מרקדאון, קישורים או רשימות עם נקודות. "
    "כתוב רק משפטים טבעיים להקראה בקול."
)


def clean_for_yemot(text: str) -> str:
    if not text:
        return "מצטער, לא הצלחתי לקבל תשובה. נסה שוב."
    text = text.replace("=", " ").replace("&", " ").replace("*", "").replace("#", "")
    text = text.replace("\n", " ").replace("\r", " ")
    text = re.sub(r"[`\"'<>()\[\]{}|_~]", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > 550:
        text = text[:550].rsplit(" ", 1)[0]
    return text


def ask_gemini(call_id: str, question: str) -> str:
    if not GEMINI_API_KEY:
        return "חסר מפתח ג'מיני בהגדרות השרת."

    history = CONVERSATIONS.get(call_id, [])
    history.append({"role": "user", "parts": [{"text": question}]})
    history = history[-6:]

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"
    )
    payload = {
        "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": history,
        "generationConfig": {"temperature": 0.4, "maxOutputTokens": 250},
    }

    try:
        resp = requests.post(url, json=payload, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        answer = (
            data.get("candidates", [{}])[0]
            .get("content", {})
            .get("parts", [{}])[0]
            .get("text", "")
        )
        answer = clean_for_yemot(answer)
        history.append({"role": "model", "parts": [{"text": answer}]})
        CONVERSATIONS[call_id] = history
        return answer
    except Exception:
        return "הייתה תקלה זמנית בחיבור לבינה המלאכותית. אנא נסה לשאול שוב."


def yemot_response(text: str) -> Response:
    return Response(text, mimetype="text/plain; charset=utf-8")


@app.route("/", methods=["GET"])
def health():
    return "OK - Yemot AI Server is running", 200


@app.route("/ask", methods=["GET", "POST"])
def ask():
    params = request.values
    call_id = params.get("ApiCallId", "default")

    if params.get("hangup") == "yes":
        CONVERSATIONS.pop(call_id, None)
        return yemot_response("OK")

    question = params.get("question", "").strip()
    if not question:
        prompt = "שלום, הגעתם לקו הבינה המלאכותית. שאלו אותי כל שאלה אחרי הצליל ולסיום הקישו סולמית"
        return yemot_response(f"read=t-{prompt}=question,no,voice")

    answer = ask_gemini(call_id, question)
    reply = f"{answer}. לשאלה נוספת דברו עכשיו ולסיום הקישו סולמית"
    return yemot_response(f"read=t-{reply}=question,no,voice")


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
