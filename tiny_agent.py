# tiny_agent.py
import datetime
from llm import call_llm

# 1. ONE simple tool (a normal Python function)
def get_time() -> str:
    return datetime.datetime.now().strftime("%I:%M %p")

# 2. Give the AI a goal and tell it about the tool
question = "What time is it right now?"
system = "If you need the current time, reply ONLY with the word: NEED_TIME"

print("1. Asking AI:", question)
ai_reply = call_llm(question, system=system).strip()
print("2. AI replied:", ai_reply)

# 3. Your Python code checks if the AI asked for help
if "NEED_TIME" in ai_reply:
    real_time = get_time()  # Python runs the tool
    print("3. Python ran get_time() and got:", real_time)

    # 4. Hand the real result back to the AI to write the final answer
    final_prompt = f"The user asked: '{question}'. The real time is {real_time}. Answer in one friendly sentence."
    final_answer = call_llm(final_prompt, system="You are a helpful assistant.")
    print("4. Final Answer:", final_answer)
else:
    print("4. Final Answer:", ai_reply)