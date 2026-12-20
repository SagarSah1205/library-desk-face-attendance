"""Gemini helpers for book suggestions and study roadmaps."""
import os
from google import genai

PROMPTS = {
    "books": "Suggest the top 5 best books for: {m}. For each give the title, author, "
             "a one-line reason, and an online link where it can be found.",
    "roadmap": "Create a detailed, step-by-step preparation roadmap for {m}. Break it into "
               "stages, list key topics per stage, a recommended timeline, and useful "
               "books or resources.",
}


def ask(kind, message):
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        return "The Gemini API key is not set. Add GEMINI_API_KEY to your environment."
    try:
        client = genai.Client(api_key=key)
        return client.models.generate_content(
            model="gemini-2.5-flash", contents=PROMPTS[kind].format(m=message)).text
    except Exception as e:
        return f"Gemini could not answer: {e}"
