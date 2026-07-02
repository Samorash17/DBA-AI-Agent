import json
import requests

from config import MODEL_NAME, OLLAMA_URL


def ask_llm(prompt):

    system_prompt = """
You are an AI Database Administrator.

Return ONLY valid JSON.

Example:

{
"action":"backup",
"database":"employees"
}
"""

    response = requests.post(

        OLLAMA_URL,

        json={

            "model": MODEL_NAME,

            "prompt": system_prompt + "\n\n" + prompt,

            "stream": False

        }

    )

    answer = response.json()["response"]

    return json.loads(answer)