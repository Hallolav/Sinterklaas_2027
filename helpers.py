"""Helpers for writing an Oulipo N-1 Sinterklaas poem.

POS tagging uses the existing spaCy model `nl_core_news_sm` (version 3.8.0, spaCy 3.8).
Previous dictionary words are looked up on https://standaardnederlands.nl.
"""

import json
import re
from pathlib import Path
from urllib.parse import quote

import requests
import spacy

BASE_URL = "https://standaardnederlands.nl"
MEMORY_FILE = Path(__file__).with_name("word_memory.json")
MAX_DEPTH = 5
NOUN_LABEL = "zelfstandig naamwoord"

_nlp = spacy.load("nl_core_news_sm")


def tagger(text: str) -> list[tuple[str, str]]:
    """Split text into tokens and return (word, Universal POS tag) pairs."""
    return [(token.text, token.pos_) for token in _nlp(text)]


def to_bold(text: str) -> str:
    """Convert ASCII letters and digits to Unicode mathematical bold."""
    bold = []
    for char in text:
        if "A" <= char <= "Z":
            bold.append(chr(0x1D400 + ord(char) - ord("A")))
        elif "a" <= char <= "z":
            bold.append(chr(0x1D41A + ord(char) - ord("a")))
        elif "0" <= char <= "9":
            bold.append(chr(0x1D7CE + ord(char) - ord("0")))
        else:
            bold.append(char)
    return "".join(bold)


class Word:
    """A noun from the poem, with a shared memory of known N-1 lookups."""

    memory: dict[str, str] = (
        json.loads(MEMORY_FILE.read_text(encoding="utf-8")) if MEMORY_FILE.exists() else {}
    )

    def __init__(self, text: str):
        self.text = text.lower()

    def previous_word_memory(self) -> str | None:
        """Return the remembered N-1 noun, or None if not looked up before."""
        return Word.memory.get(self.text)

    def previous_word_online(self) -> str:
        """Follow 'vorige woord' links until a noun is found (max 5 steps)."""
        path = f"/woord/{quote(self.text[0])}/{quote(self.text)}/"
        response = requests.get(BASE_URL + path, timeout=10)
        if response.status_code == 404:
            return "[ERROR: not found]"
        response.raise_for_status()

        for _ in range(MAX_DEPTH):
            previous = re.search(r'rel="prev" href="([^"]+)"', response.text)
            if previous is None:
                return "[ERROR: no previous word]"
            response = requests.get(BASE_URL + previous.group(1), timeout=10)
            response.raise_for_status()
            if NOUN_LABEL in re.findall(r'class="sn-lemma__pos">.*?>([^<]+)<', response.text):
                return re.search(r'<h1 class="sn-h1">([^<]+)</h1>', response.text).group(1).strip()
        return "[ERROR: max depth]"

    def previous_word(self) -> str:
        """Return the N-1 noun from memory, or look it up online and remember it."""
        result = self.previous_word_memory()
        if result is None:
            result = self.previous_word_online()
            Word.memory[self.text] = result
        return result

    @staticmethod
    def save_memory() -> None:
        """Write the memory to word_memory.json."""
        MEMORY_FILE.write_text(json.dumps(Word.memory, ensure_ascii=False, indent=2), encoding="utf-8")


def sinterklaasify(text: str) -> str:
    """Replace every noun by its N-1 noun (in bold), keeping all other text intact."""
    result = []
    cursor = 0
    for token, pos in tagger(text):
        start = text.find(token, cursor)
        result.append(text[cursor:start])
        cursor = start + len(token)

        if pos != "NOUN":
            result.append(token)
            continue

        replacement = Word(token).previous_word()
        if token[0].isupper() and not replacement.startswith("["):
            replacement = replacement[0].upper() + replacement[1:]
        result.append(to_bold(replacement))

    result.append(text[cursor:])
    Word.save_memory()
    return "".join(result)
