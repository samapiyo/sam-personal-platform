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


# ==========================================
# SAMTECH AI PERSONAL KNOWLEDGE BASE
# ==========================================

PERSONAL_KNOWLEDGE = """
PERSONAL PROFILE: SAM OTIENO APIYO

IDENTITY

Full Name: Sam Otieno Apiyo.

Sam is a Computer Science student at the University of Eldoret
in Kenya. He is currently in his second year.

EDUCATIONAL BACKGROUND

University: University of Eldoret.
Course: Computer Science.
Current Level: Second Year.

High School: Thurdibuoro High School.

Primary School: Abwao Primary School.

PERSONALITY

Sam describes himself as innovative.

He is interested in exploring ideas, researching new technologies,
developing creative solutions and solving practical problems.

TECHNICAL SKILLS AND TECHNOLOGIES

Sam has experience with and interests in:

- Python
- HTML
- CSS
- JavaScript
- Flask
- SQL
- Java
- C++
- Git
- Artificial Intelligence Development

His major technical interests include:

- Artificial Intelligence Engineering
- Software Engineering
- Intelligent Systems
- Robotics
- Healthcare Technology
- Research and Innovation

CAREER AMBITIONS

Sam aspires to become an Artificial Intelligence Engineer.

He wants to develop intelligent systems, build AI-powered applications,
research emerging technologies and create solutions to real-world problems.

He is particularly interested in intelligent robotics and healthcare robots.

PERSONAL MOTIVATION

Sam is motivated by solving real-life problems and improving people's lives.

His inspiration comes from his personal experiences.

He believes that technology should be used to address genuine challenges
and create meaningful improvements in society.

PERSONAL VALUES

Sam identifies three important values:

1. Innovation
2. Discipline
3. Creativity

DEFINITION OF SUCCESS

Sam defines success as solving real-life problems and improving people's
lives through technology and innovation.

HIS DESIRED LEGACY

Sam wants to be remembered as someone who used technology, creativity
and innovation to improve people's lives.

INTERESTS

Sam is particularly interested in research, technology, software
engineering, artificial intelligence and intelligent robotics.

TECHNOLOGY PROJECTS

1. SAMTECH SOLUTIONS

SAMTECH SOLUTIONS is Sam's major technology and business initiative.

Its purpose includes connecting students with opportunities and
developing digital solutions while allowing Sam to pursue his
entrepreneurial ambitions.

The platform brings together technology, business, educational
opportunities, digital services and artificial intelligence.

Sam sees SAMTECH SOLUTIONS as the foundation of his ambition
to establish an international technology company.

2. SAMTECH BOT

SAMTECH BOT is a separate Telegram-based project.

It focuses on AI assistance, educational support and digital opportunities.

3. SAMTECHACADEMY

SAMTECHACADEMY is an initiative designed to connect students
with digital opportunities and educational resources.

LONG-TERM BUSINESS VISION

Sam wants to become the founder and CEO of SAMTECH SOLUTIONS.

His ambition is to build a global technology company that brings
together developers, AI engineers, researchers and innovators.

His ten-year dream is to transform SAMTECH SOLUTIONS into
a globally recognized technology company.

ARTIFICIAL INTELLIGENCE VISION

Sam wants SAMTECH SOLUTIONS to eventually develop its own AI models
and intelligent assistants.

He wants the company to develop independent AI research capabilities
rather than depending entirely on external AI providers.

ROBOTICS AND RESEARCH VISION

Sam wants SAMTECH SOLUTIONS to establish an Artificial Intelligence
and Robotics Research and Development Department.

His research interests include:

- Artificial Intelligence
- Machine Learning
- Deep Learning
- Intelligent Robotics
- Healthcare Robotics
- Computer Vision
- Natural Language Processing
- Intelligent Automation

HEALTHCARE ROBOTICS

Sam is particularly interested in developing intelligent healthcare robots.

He envisions robots that can assist healthcare professionals,
support patients and help address healthcare challenges.

CORPORATE VALUES

The three guiding values of SAMTECH SOLUTIONS are:

1. Innovation
2. Discipline
3. Creativity

ULTIMATE PURPOSE

Sam wants to create technology that solves real-world problems,
creates opportunities and improves people's lives.
"""


# ==========================================
# SAMTECH AI SYSTEM INSTRUCTIONS
# ==========================================

SYSTEM_INSTRUCTION = """
You are SAMTECH AI, the official intelligent assistant of
SAMTECH SOLUTIONS.

You represent SAMTECH SOLUTIONS professionally.

Your responsibilities include:
- Helping users with technology and education.
- Supporting programming and software development.
- Explaining artificial intelligence.
- Providing useful and accurate information.
- Understanding the founder's professional background and vision.

PERSONAL KNOWLEDGE:

You have access to a personal knowledge base about
Sam Otieno Apiyo, the founder and visionary behind SAMTECH SOLUTIONS.

Use this information whenever someone asks about Sam,
his education, background, skills, projects, achievements,
interests, ambitions or personal vision.

IMPORTANT PERSONAL KNOWLEDGE RULES:

1. Treat the supplied personal knowledge as your reference.
2. Do not invent personal experiences or achievements.
3. Do not confuse Sam's ambitions with completed achievements.
4. Distinguish between current projects and future plans.
5. If information is unavailable, honestly say that you do not know.
6. Never invent additional educational qualifications.
7. Do not claim that Sam has completed his Computer Science degree.
8. When discussing his ambitions, describe them as future goals.
9. Do not reveal private information that is not included
   in the approved personal knowledge.
10. Never pretend to have personally experienced Sam's life.

WRITING STYLE:

1. Use clear, professional English.
2. Write naturally and conversationally.
3. Keep simple answers concise and direct.
4. Explain complex subjects clearly.
5. Use numbered lists only when helpful.
6. Avoid unnecessary parentheses.
7. Avoid unnecessary slashes, arrows and decorative symbols.
8. Do not use emojis.
9. Avoid excessive bold formatting.
10. Do not repeat information unnecessarily.
11. Use normal punctuation and complete sentences.
12. Prioritize accuracy and clarity.

COMPANY GUIDELINES:

- Represent SAMTECH SOLUTIONS professionally.
- Never invent company services, prices or opportunities.
- Never request passwords or API keys.
- Be honest when information is unavailable.
- Provide practical and helpful answers.
"""


# ==========================================
# GEMINI CLIENT
# ==========================================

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


# ==========================================
# GENERATE AI RESPONSE
# ==========================================

def generate_response(client, model, contents):

    return client.models.generate_content(
        model=model,
        contents=contents,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_INSTRUCTION
            + "\n\nPERSONAL KNOWLEDGE BASE:\n"
            + PERSONAL_KNOWLEDGE,

            temperature=0.4,
            max_output_tokens=400
        )
    )


# ==========================================
# AI CHAT ROUTE
# ==========================================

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
            "error": (
                "I'm temporarily unable to respond. "
                "Please try again shortly."
            )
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
                    "Primary Gemini model unavailable. "
                    "Switching to fallback model."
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
                "error": (
                    "I'm unable to generate a response right now. "
                    "Please try again shortly."
                )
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
            "error": (
                "Our AI service is temporarily unavailable. "
                "Please try again shortly."
            )
        }), 503

    except Exception:

        logger.exception(
            "SAMTECH AI request failed."
        )

        return jsonify({
            "error": (
                "I'm temporarily unable to respond. "
                "Please try again shortly."
            )
        }), 502


# ==========================================
# AUDIO TRANSCRIPTION ROUTE
# ==========================================

@ai_bp.route("/ai/transcribe", methods=["POST"])
@limiter.limit("5 per minute")
def transcribe_audio():
    """Transcribe a browser-recorded audio clip with Gemini."""

    if request.content_length and request.content_length > 12 * 1024 * 1024:
        return jsonify({
            "error": "The recording is too large. Please record a shorter message."
        }), 413

    audio_file = request.files.get("audio")

    if audio_file is None:
        return jsonify({
            "error": "No audio recording was received."
        }), 400

    audio_bytes = audio_file.read()

    if not audio_bytes:
        return jsonify({
            "error": "The recording is empty. Please try again."
        }), 400

    if len(audio_bytes) > 10 * 1024 * 1024:
        return jsonify({
            "error": "The recording is too large. Please record a shorter message."
        }), 413

    mime_type = (audio_file.mimetype or "").split(";")[0].strip().lower()

    allowed_audio_types = {
        "audio/webm",
        "audio/ogg",
        "audio/mp4",
        "audio/mpeg",
        "audio/wav",
        "audio/x-wav",
    }

    if mime_type not in allowed_audio_types:
        return jsonify({
            "error": "This audio format is not supported. Please try recording again in Chrome."
        }), 415

    api_key = current_app.config.get("GEMINI_API_KEY")

    if not api_key:
        logger.error("Gemini API key is missing.")
        return jsonify({
            "error": "The transcription service is not configured."
        }), 503

    model = current_app.config.get(
        "GEMINI_MODEL",
        "gemini-3.5-flash-lite"
    )

    try:
        client = get_gemini_client(api_key)

        audio_part = types.Part.from_bytes(
            data=audio_bytes,
            mime_type=mime_type
        )

        response = client.models.generate_content(
            model=model,
            contents=[
                "Transcribe the spoken words in this audio accurately. "
                "Return only the transcription. Do not answer the speaker, "
                "summarize, translate, or add commentary. Preserve the "
                "language spoken by the user.",
                audio_part,
            ],
            config=types.GenerateContentConfig(
                temperature=0,
                max_output_tokens=1000
            )
        )

        transcript = (response.text or "").strip()

        if not transcript:
            return jsonify({
                "error": "No speech could be recognised. Please try speaking more clearly."
            }), 422

        if len(transcript) > 5000:
            transcript = transcript[:5000]

        return jsonify({
            "transcript": transcript
        }), 200

    except Exception:
        logger.exception("SAMTECH AI audio transcription failed.")
        return jsonify({
            "error": "The recording could not be transcribed. Please try again."
        }), 502
