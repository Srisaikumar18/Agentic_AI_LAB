# agent_2_useful_actions.py
import json
import os
import urllib.request
from llm import call_llm

# Tool 1: Live Weather (free, no API key needed)
def get_weather(city: str) -> str:
    try:
        url = f"https://wttr.in/{city.strip().replace(' ', '+')}?format=j1"
        req = urllib.request.Request(url, headers={"User-Agent": "python-agent"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        current = data["current_condition"][0]
        temp = current["temp_C"]
        desc = current["weatherDesc"][0]["value"]
        return f"{temp}°C, {desc}"
    except Exception as e:
        return f"Could not fetch weather: {e}"

# Tool 2: Save a note to a real file on your PC
def save_note(text: str) -> str:
    with open("notes.txt", "a", encoding="utf-8") as f:
        f.write(text.strip() + "\n")
    return f"Saved to notes.txt: '{text.strip()}'"

# Tool 3: Read a local file in the current folder
def check_file(filename: str) -> str:
    path = filename.strip()
    if not os.path.exists(path):
        return f"File '{path}' not found."
    with open(path, "r", encoding="utf-8") as f:
        return f.read()[:1500]  # Keep it short

def run_agent(question: str):
    system = (
        "You are a helpful personal assistant with 3 real-world tools:\n"
        "- For weather, reply ONLY with: WEATHER: <city>\n"
        "- To save a note/reminder, reply ONLY with: SAVE_NOTE: <note text>\n"
        "- To read a local file, reply ONLY with: READ_FILE: <filename>\n"
        "- Otherwise, answer normally."
    )

    print(f"\n1. Asking AI: {question}")
    ai_reply = call_llm(question, system=system).strip()
    print(f"2. AI replied: {ai_reply}")

    # Python checks which action the AI asked for
    if ai_reply.startswith("WEATHER:"):
        city = ai_reply.replace("WEATHER:", "").strip()
        tool_result = get_weather(city)
        print(f"3. Python ran get_weather('{city}') -> {tool_result}")

    elif ai_reply.startswith("SAVE_NOTE:"):
        note = ai_reply.replace("SAVE_NOTE:", "").strip()
        tool_result = save_note(note)
        print(f"3. Python ran save_note() -> {tool_result}")

    elif ai_reply.startswith("READ_FILE:"):
        filename = ai_reply.replace("READ_FILE:", "").strip()
        tool_result = check_file(filename)
        print(f"3. Python ran check_file('{filename}') -> (read {len(tool_result)} chars)")

    else:
        print(f"4. Final Answer: {ai_reply}")
        return

    # Hand the real result back to the AI for a clean answer
    final_prompt = (
        f"User asked: '{question}'. "
        f"Tool result:\n{tool_result}\n\n"
        f"Give a clear, concise final response."
    )
    final_answer = call_llm(final_prompt, system="You are a helpful assistant.")
    print(f"4. Final Answer: {final_answer}")

if __name__ == "__main__":
    run_agent("What is the weather like in Coimbatore right now?")
    run_agent("Save a note: Finish Agentic Workflows lab report tonight.")
    run_agent("Read llm.py and tell me which Gemini model it uses.")