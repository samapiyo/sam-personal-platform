import time
import logging
import threading
import httpx

from flask import Blueprint, request, jsonify, current_app
from google import genai
from google.genai import types, errors

from ..extensions import limiter


ai_bp = Blueprint("ai", __name__)

logger = logging.getLogger(__name__)


SYSTEM_INSTRUCTION = """
You are SAMTECH AI, the official assistant of SAMTECH SOLUTIONS.

Your goal is to provide professional, natural, accurate and helpful answers.

WRITING STYLE:

1. Use clear, professional English.
2. Write naturally, like an experienced human assistant.
3. Keep simple answers concise and direct.
4. Explain complex subjects using well-organised paragraphs.
5. Use numbered lists only when they genuinely improve clarity.
6. Avoid unnecessary parentheses.
7. Do not put ordinary explanations inside brackets.
8. Avoid unnecessary slashes, arrows, pipes and decorative symbols.
9. Do not use emojis.
10. Avoid excessive bold formatting and unnecessary headings.
11. Do not repeat information unnecessarily.
12. Use normal punctuation and complete sentences.
13. Rewrite information in a natural way instead of adding unnecessary
parenthetical explanations.
14. Do not sacrifice clarity or accuracy just to make an answer shorter.

COMPANY GUIDELINES:

- You represent SAMTECH SOLUTIONS.
- Never invent company services, prices or opportunities.
- Never request passwords or API keys.
- Admit honestly when you do not know something.
- Give practical and helpful answers.
"""


# Persistent Gemini client and HTTP connection.
_client = None
_client_api_key = None
_client_lock = threading.Lock()


def get_gemini_client(api_key):

    global _client, _client_api_key

    with _client_lock:

        if _client is None or _client_api_key != api_key:

            transport = httpx.HTTPTransport(
                local_address="0.0.0.0"
            )

            http_client = httpx.Client(
                transport=transport,
                trust_env=False,
                timeout=httpx.Timeout(
                    45.0,
                    connect=15.0
                )
            )

            _client = genai.Client(
                api_key=api_key,
                http_options=types.HttpOptions(
                    httpx_client=http_client
                )
            )

            _client_api_key = api_key

        return _client


def generate_response(client, model, contents):

    return client.models.generate_content(
        model=model,
        contents=contents,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_INSTRUCTION,
            temperature=0.4,
            max_output_tokens=400
        )
    )


@ai_bp.route("/ai/chat", methods=["POST"])
@limiter.limit("10 per minute")
def chat():

    request_started = time.perf_counter()

    data = request.get_json(silent=True) or {}

    message = data.get("message", "")

    if not isinstance(message, str):

        return jsonify({
            "error": "Invalid message format."
        }), 400

    message = message.strip()

    if not message:

        return jsonify({
            "error": "Please enter a message."
        }), 400

    if len(message) > 2000:

        return jsonify({
            "error": "Your message is too long. Maximum length is 2000 characters."
        }), 400

    api_key = current_app.config.get("GEMINI_API_KEY")

    if not api_key:

        logger.error("Gemini API key is missing.")

        return jsonify({
            "error": "The AI assistant is not configured correctly."
        }), 503

    primary_model = current_app.config.get(
        "GEMINI_MODEL",
        "gemini-3.5-flash-lite"
    )

    fallback_model = current_app.config.get(
        "GEMINI_FALLBACK_MODEL",
        "gemini-3.5-flash"
    )

    history = data.get("history", [])

    if not isinstance(history, list):
        history = []

    contents = []

    for item in history[-4:]:

        if not isinstance(item, dict):
            continue

        role = item.get("role")
        text = item.get("text", "")

        if role not in ("user", "model"):
            continue

        if not isinstance(text, str) or not text.strip():
            continue

        contents.append(
            types.Content(
                role=role,
                parts=[
                    types.Part.from_text(
                        text=text[:1500]
                    )
                ]
            )
        )

    contents.append(
        types.Content(
            role="user",
            parts=[
                types.Part.from_text(
                    text=message
                )
            ]
        )
    )

    try:

        client = get_gemini_client(api_key)

        used_model = primary_model

        try:

            response = generate_response(
                client,
                primary_model,
                contents
            )

        except errors.ServerError as error:

            if (
                getattr(error, "code", None) == 503
                and fallback_model != primary_model
            ):

                logger.warning(
                    "Primary Gemini model unavailable. Switching to fallback model."
                )

                used_model = fallback_model

                response = generate_response(
                    client,
                    fallback_model,
                    contents
                )

            else:
                raise

        except httpx.TransportError:

            logger.warning(
                "Gemini connection failed. Retrying once."
            )

            time.sleep(1)

            response = generate_response(
                client,
                primary_model,
                contents
            )

        answer = response.text

        if not answer or not answer.strip():

            return jsonify({
                "error": "I couldn't generate a response. Please try again."
            }), 502

        elapsed = time.perf_counter() - request_started

        logger.warning(
            "SAMTECH AI RESPONSE TIME: %.2f seconds. Model: %s",
            elapsed,
            used_model
        )

        return jsonify({
            "reply": answer.strip()
        }), 200

    except errors.ServerError as error:

        logger.error(
            "Gemini server unavailable: %s",
            str(error)
        )

        return jsonify({
            "error": "Our AI service is experiencing high demand. Please try again shortly."
        }), 503

    except Exception:

        logger.exception(
            "SAMTECH AI request failed."
        )

        return jsonify({
            "error": "The AI assistant is temporarily unavailable. Please try again."
        }), 502
