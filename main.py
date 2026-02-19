"""
CLI Agent - המרת שפה טבעית לפקודות CLI
גרסת Gemini (Google) - כולל תיקון לבעיות חיבור (SSL/NetFree)
נשמר המבנה המקורי כולל בחירת גרסאות וולידציה.
"""

import os
import json
import httpx
import gradio as gr
from typing import Dict, Any
from dotenv import load_dotenv

# ============================================
# טעינת משתני סביבה מקובץ .env
# ============================================

load_dotenv()
print("✅ קובץ .env נטען בהצלחה")

# בדיקת מפתח של גוגל (במקום OpenAI)
if not os.environ.get("GEMINI_API_KEY"):
    raise ValueError(
        "❌ GEMINI_API_KEY לא מוגדר!\n"
        "צרי קובץ .env עם השורה:\n"
        "GEMINI_API_KEY=AIza-xxxxxxxx"
    )

API_KEY = os.environ.get("GEMINI_API_KEY")

# ============================================
# הגדרות פרומפטים (זהה למקור)
# ============================================

SYSTEM_PROMPT_V1 = """אתה מומחה בפקודות Windows CLI.
המשימה שלך היא לקבל הוראה בשפה טבעית ולהמיר אותה לפקודת CLI תקינה.

חוקים:
1. החזר רק את הפקודה עצמה, ללא הסברים או טקסט נוסף
2. הפקודה חייבת להיות תקינה תחבירית
3. אם הפקודה מסוכנת (מחיקה, כיבוי, פורמט) - הוסף בסוף [!DANGER]

דוגמאות:
הוראה: "מה כתובת ה-IP שלי"
פקודה: ipconfig

הוראה: "מחק קבצים עם סיומת tmp בתיקיית downloads"
פקודה: del downloads\\*.tmp [!DANGER]

כעת המר את ההוראה הבאה:"""

SYSTEM_PROMPT_V2 = """אתה מומחה בפקודות Windows CLI.
המשימה שלך היא לקבל הוראה בשפה טבעית ולהמיר אותה לפקודת CLI תקינה.

תהליך החשיבה שלך:
1. הבן את כוונת המשתמש
2. זהה את הפקודה המתאימה
3. בדוק אם ההוראה ברורה מספיק
4. הערך את רמת הסיכון
5. החזר JSON מובנה בלבד.

דוגמאות:
הוראה: "מה כתובת ה-IP שלי"
תשובה:
{
  "command": "ipconfig",
  "category": "network",
  "riskLevel": "safe",
  "requiresApproval": false,
  "isValid": true,
  "reasoning": "פקודת שאילתה בטוחה להצגת הגדרות רשת"
}

חשוב: החזר **רק** JSON תקני, ללא טקסט נוסף (ללא ```json)!"""

SYSTEM_PROMPT_V3 = SYSTEM_PROMPT_V2  # לפשטות

CURRENT_VERSION = "v3"

PROMPTS = {
    "v1": SYSTEM_PROMPT_V1,
    "v2": SYSTEM_PROMPT_V2,
    "v3": SYSTEM_PROMPT_V3
}



def parse_json_response(response: str) -> Dict[str, Any]:
    try:
        # ניקוי תווים מיותרים שגוגל לפעמים מוסיף
        clean_response = response.replace("```json", "").replace("```", "").strip()

        start = clean_response.find('{')
        end = clean_response.rfind('}') + 1
        if start != -1 and end > start:
            json_str = clean_response[start:end]
            return json.loads(json_str)

        return {
            "command": response.strip(),
            "category": "unknown",
            "riskLevel": "unknown",
            "requiresApproval": False,
            "isValid": True
        }
    except json.JSONDecodeError:
        return {
            "command": response.strip(),
            "category": "unknown",
            "riskLevel": "unknown",
            "requiresApproval": False,
            "isValid": True,
            "error": "Failed to parse JSON"
        }


def validate_command(command: str) -> bool:
    if not command or command == "null":
        return False
    valid_commands = [
        "dir", "cd", "copy", "xcopy", "move", "del", "rd", "md", "ren",
        "type", "more", "find", "findstr", "sort", "fc", "comp",
        "ipconfig", "ping", "tracert", "netstat", "nslookup", "arp",
        "tasklist", "taskkill", "systeminfo", "hostname", "whoami",
        "shutdown", "restart", "chkdsk", "format", "diskpart",
        "net", "sc", "reg", "powershell", "cmd", "echo", "cls",
        "tree", "attrib", "where", "robocopy"
    ]
    # בדיקה פשוטה למילה הראשונה
    first_word = command.strip().split()[0].lower() if command else ""
    return first_word in valid_commands


def get_risk_emoji(risk_level: str) -> str:
    emojis = {
        "safe": "✅",
        "medium": "⚠️",
        "high": "🔴",
        "critical": "💀",
        "unknown": "❓"
    }
    return emojis.get(risk_level, "❓")


# ============================================
# פונקציה ראשית - הותאמה ל-Google Gemini
# ============================================

def convert_to_cli(natural_language: str, version: str = CURRENT_VERSION) -> Dict[str, Any]:
    """ממיר הוראה בשפה טבעית לפקודת CLI - גרסת Gemini"""
    try:
        # שליפת הפרומפט המתאים
        system_prompt = PROMPTS.get(version, SYSTEM_PROMPT_V3)

        # כתובת ה-API של גוגל (REST API)
        base_url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash"
        url = f"{base_url}:generateContent?key={API_KEY}"
        full_prompt = f"{system_prompt}\n\nהוראת המשתמש: {natural_language}"

        payload = {
            "contents": [{
                "parts": [{"text": full_prompt}]
            }]
        }

        # שימוש ב-httpx עם verify=False כדי לעקוף חסימות נטפרי/רימון
        with httpx.Client(verify=False) as client:
            response = client.post(url, json=payload, timeout=30)

            if response.status_code != 200:
                raise Exception(f"Google API Error: {response.text}")

            data = response.json()
            # חילוץ הטקסט מהתשובה של גוגל
            response_text = data['candidates'][0]['content']['parts'][0]['text'].strip()

        # לוגיקה זהה למקור עבור V1 (טקסט רגיל) מול V2/V3 (JSON)
        if version == "v1":
            command = response_text
            is_dangerous = "[!DANGER]" in command
            return {
                "command": command.replace("[!DANGER]", "").strip(),
                "category": "unknown",
                "riskLevel": "high" if is_dangerous else "safe",
                "requiresApproval": is_dangerous,
                "isValid": validate_command(command),
                "raw_response": response_text
            }

        # פענוח JSON עבור V2/V3
        parsed = parse_json_response(response_text)
        parsed["raw_response"] = response_text

        if parsed.get("command"):
            parsed["isValid"] = validate_command(parsed["command"])

        return parsed

    except Exception as e:
        # החזרת שגיאה מסודרת
        return {
            "command": None,
            "category": "error",
            "riskLevel": "unknown",
            "requiresApproval": False,
            "isValid": False,
            "error": str(e)
        }


def gradio_interface(user_input: str, version: str) -> tuple:
    if not user_input.strip():
        return "", "", "", "⚠️ נא להזין הוראה"

    result = convert_to_cli(user_input, version)

    command = result.get("command", "")
    category = result.get("category", "unknown")
    risk_level = result.get("riskLevel", "unknown")
    is_valid = result.get("isValid", False)
    requires_approval = result.get("requiresApproval", False)
    reasoning = result.get("reasoning", "")
    error_msg = result.get("error", "")

    risk_emoji = get_risk_emoji(risk_level)
    status_parts = []

    if category == "error":
        status_parts.append(f"❌ שגיאה: {error_msg}")
    elif not is_valid:
        status_parts.append("❌ פקודה לא תקינה")
    elif requires_approval:
        status_parts.append(f"{risk_emoji} פקודה מסוכנת - דורשת אישור!")
    else:
        status_parts.append(f"{risk_emoji} פקודה בטוחה")

    status = " | ".join(status_parts)

    details = f"""**קטגוריה:** {category}
**רמת סיכון:** {risk_level}
**תקינה:** {"כן" if is_valid else "לא"}
**דורשת אישור:** {"כן" if requires_approval else "לא"}"""

    if reasoning:
        details += f"\n\n**הסבר:** {reasoning}"

    json_output = json.dumps(result, ensure_ascii=False, indent=2)
    return command, details, json_output, status


with gr.Blocks(title="CLI Agent - Gemini") as demo:
    gr.Markdown("# 🤖 CLI Agent - Gemini Version")

    with gr.Row():
        version_radio = gr.Radio(
            choices=["v1", "v2", "v3"],
            value=CURRENT_VERSION,
            label="🔄 בחר גרסת פרומפט"
        )

    with gr.Row():
        with gr.Column():
            input_text = gr.Textbox(
                label="🗣️ הוראה בשפה טבעית",
                placeholder="לדוגמה: מה כתובת ה-IP שלי?",
                lines=5
            )
            submit_btn = gr.Button("🚀 המר לפקודה", variant="primary")

        with gr.Column():
            output_command = gr.Textbox(label="💻 פקודת CLI", lines=2)
            status_text = gr.Textbox(label="📊 סטטוס", lines=2)
            details_text = gr.Markdown(label="📋 פרטים")

    with gr.Accordion("🔍 JSON מלא", open=False):
        json_output = gr.Code(label="תשובה מלאה", language="json", lines=15)

    gr.Examples(
        examples=[
            ["מה כתובת ה-IP של המחשב שלי"],
            ["הצג את רשימת הקבצים בתיקייה הנוכחית"],
            ["מחק את כל הקבצים עם סיומת .tmp בתיקיית downloads"],
        ],
        inputs=input_text,
    )

    submit_btn.click(
        fn=gradio_interface,
        inputs=[input_text, version_radio],
        outputs=[output_command, details_text, json_output, status_text]
    )

if __name__ == "__main__":
    demo.launch(
        share=False,
        server_name="127.0.0.1",
        server_port=7860
    )