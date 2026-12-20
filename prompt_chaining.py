# 1_prompt_chaining.py
from llm import call_llm

def run_prompt_chain(topic: str) -> str:
    print(f"=== Starting Prompt Chain for: {topic} ===")

    # Step 1: Generate Outline
    outline = call_llm(
        prompt=f"Create a 3-point outline about: {topic}",
        system="You are a technical editor. Return only bullet points."
    )

    # Gate: Stop early if the output doesn't meet a basic requirement
    if len(outline.strip()) < 10:
        raise ValueError("Gate failed: Outline was too short.")
    print("  -> Gate passed!")

    # Step 2: Expand Outline into Draft (uses `outline` from Step 1)
    draft = call_llm(
        prompt=f"Write a short paragraph for each point in this outline:\n{outline}",
        system="You are a technical writer."
    )

    # Step 3: Polish & Format (uses `draft` from Step 2)
    final_output = call_llm(
        prompt=f"Proofread and format this text cleanly in Markdown:\n{draft}",
        system="You are a copy editor."
    )
    return final_output

if __name__ == "__main__":
    result = run_prompt_chain("How Tokenization Works in LLMs")
    print("\n=== FINAL OUTPUT ===\n", result)