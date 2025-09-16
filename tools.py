import re
from datetime import datetime
import os

def slugify(text: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]+", "_", text.strip())[:60] or "query"

def save_to_txt(data: str, filename: str = "research_output.txt"):
    os.makedirs("outputs", exist_ok=True)
    if filename == "research_output.txt":
        # дневен файл
        day = datetime.now().strftime("%Y-%m-%d")
        filename = f"outputs/research_output_{day}.txt"
    formatted_text = f"--- Research Output ---\n\n{data}\n\n"
    with open(filename, "a", encoding="utf-8") as f:
        f.write(formatted_text)
    return f"Data successfully saved to {filename}"
