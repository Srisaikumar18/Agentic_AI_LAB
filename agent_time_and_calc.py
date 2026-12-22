# agent_1_time_and_calc.py
import datetime
import math
from llm import call_llm

# Tool 1: Real computer clock
def get_time() -> str:
    return datetime.datetime.now().strftime("%I:%M %p")

# Tool 2: Safe Python calculator
def calculator(expression: str) -> str:
    allowed = {"sqrt": math.sqrt, "pow": pow, "abs": abs, "round": round}
    try:
        return str(eval(expression, {"__builtins__": {}}, allowed))
    except Exception as e:
        return f"Math error: {e}"

def run_agent(question: str):
    system = (
        "You are a helpful AI agent with 2 tools:\n"
        "- If you need the current time, reply ONLY with: NEED_TIME\n"
        "- If you need to calculate math, reply ONLY with: NEED_CALC: <expression>\n"
        "  (Example: NEED_CALC: sqrt(144) * 15)\n"
        "- Otherwise, just answer the question directly."
    )

    print(f"\n1. Asking AI: {question}")
    ai_reply = call_llm(question, system=system).strip()
    print(f"2. AI replied: {ai_reply}")

    # Step 3: Python checks WHICH tool the AI asked for
    if ai_reply.startswith("NEED_TIME"):
        tool_result = get_time()
        print(f"3. Python ran get_time() -> {tool_result}")

    elif ai_reply.startswith("NEED_CALC:"):
        expression = ai_reply.replace("NEED_CALC:", "").strip()
        tool_result = calculator(expression)
        print(f"3. Python ran calculator('{expression}') -> {tool_result}")

    else:
        print(f"4. Final Answer: {ai_reply}")
        return

    # Step 4: Hand the real result back to the AI for the final sentence
    final_prompt = (
        f"User asked: '{question}'. "
        f"The tool returned: {tool_result}. "
        f"Write a clear, friendly 1-sentence final answer."
    )
    final_answer = call_llm(final_prompt, system="You are a helpful assistant.")
    print(f"4. Final Answer: {final_answer}")

if __name__ == "__main__":
    run_agent("What is the square root of 2025 multiplied by 14?")
    run_agent("What time is it right now?")
    run_agent("What is the capital of Japan?")