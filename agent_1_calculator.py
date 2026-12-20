# agent_1_calculator.py
import re
from llm import call_llm

# 1. Define real Python tools the agent can use
def calculate(expression: str) -> str:
    """Safely evaluate a basic math expression."""
    allowed = set("0123456789+-*/(). %")
    if not all(c in allowed for c in expression):
        return "Error: Only basic math characters are allowed."
    try:
        return str(eval(expression))
    except Exception as e:
        return f"Error: {e}"

def km_to_miles(km: str) -> str:
    try:
        return f"{float(km) * 0.621371:.2f} miles"
    except ValueError:
        return "Error: Invalid number."

TOOLS = {
    "calculate": calculate,
    "km_to_miles": km_to_miles,
}

# 2. System prompt teaches the LLM the exact format to request a tool
SYSTEM_PROMPT = """
You are a helpful agent with access to these tools:
- calculate(expression): evaluates math like "25 * 4 + 10"
- km_to_miles(km): converts kilometers to miles like "42.2"

To use a tool, reply in EXACTLY this format:
ACTION: tool_name(argument)

When you have the final answer for the user, reply in EXACTLY this format:
FINAL: your clear answer here
"""

# 3. The Agent Loop
def run_agent(user_question: str, max_steps: int = 5) -> str:
    print(f"=== Agent 1 Starting: '{user_question}' ===")
    scratchpad = f"User question: {user_question}\n"

    for step in range(1, max_steps + 1):
        reply = call_llm(prompt=scratchpad, system=SYSTEM_PROMPT).strip()
        print(f"\n[Step {step} LLM Thought/Output]:\n{reply}")

        # Case A: Agent is done
        if reply.startswith("FINAL:"):
            return reply.replace("FINAL:", "").strip()

        # Case B: Agent wants to call a tool
        match = re.match(r"ACTION:\s*(\w+)\((.*)\)", reply)
        if match:
            tool_name = match.group(1)
            tool_arg = match.group(2).strip().strip('"').strip("'")

            if tool_name in TOOLS:
                observation = TOOLS[tool_name](tool_arg)
            else:
                observation = f"Error: Unknown tool '{tool_name}'"

            print(f"  -> [Tool Executed]: {tool_name}({tool_arg}) = {observation}")
            # Feed the tool output back into the agent's memory
            scratchpad += f"\n{reply}\nOBSERVATION: {observation}\n"
        else:
            # Fallback if LLM forgot the format
            scratchpad += f"\n{reply}\nPlease respond with ACTION: tool(arg) or FINAL: answer.\n"

    return "Stopped: reached max steps."

if __name__ == "__main__":
    answer = run_agent("What is 145 * 38, and how many miles is 150 km?")
    print("\n=== FINAL ANSWER ===\n", answer)