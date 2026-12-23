"""Rewrite text in my voice with the model served by ./serve.sh (llama.cpp on port 8080)."""
import re
import tomllib

from openai import OpenAI

SERVER_URL = "http://localhost:8080/v1"
CONFIG = tomllib.load(open("config.toml", "rb"))
THINK = re.compile(r"<think>.*?</think>", re.S)

llm = OpenAI(base_url=SERVER_URL, api_key="not-needed")


def split_into_pieces(text, max_words=300):
    """The model was trained on pieces up to ~400 words, so long text is rewritten in parts."""
    pieces, current = [], []
    for paragraph in text.split("\n\n"):
        current.append(paragraph)
        if len(" ".join(current).split()) >= max_words:
            pieces.append("\n\n".join(current))
            current = []
    if current:
        pieces.append("\n\n".join(current))
    return pieces


def rewrite_piece(piece, temperature=0.7):
    reply = llm.chat.completions.create(
        model="my-voice",  # llama-server serves one model and ignores the name
        messages=[{"role": "system", "content": CONFIG["instruction"]},
                  {"role": "user", "content": piece}],
        temperature=temperature,
        top_p=0.8,
        max_tokens=1500,
        # Qwen3.5 thinks by default; the adapter was trained with thinking off.
        extra_body={"top_k": 20, "chat_template_kwargs": {"enable_thinking": False}},
    )
    return THINK.sub("", reply.choices[0].message.content).strip()


def rewrite(text, temperature=0.7):
    return "\n\n".join(rewrite_piece(p, temperature) for p in split_into_pieces(text))


def server_is_up():
    try:
        llm.models.list()
        return True
    except Exception:
        return False
