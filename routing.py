# 2_routing.py
from llm import call_llm

def classify_intent(query: str) -> str:
    """Ask the LLM to return a single category label."""
    prompt = (
        "Classify this user query into exactly ONE word: "
        "SQL, TESTING, or GENERAL.\n\n"
        f"Query: {query}"
    )
    raw = call_llm(prompt, system="Output ONLY one word: SQL, TESTING, or GENERAL.")
    label = raw.strip().upper()

    # Safe fallback in case the LLM adds extra words
    for valid in ("SQL", "TESTING", "GENERAL"):
        if valid in label:
            return valid
    return "GENERAL"

def route_query(query: str) -> str:
    print(f"=== Routing Query: '{query}' ===")
    category = classify_intent(query)
    print(f"  -> Routed to: [{category}]")

    if category == "SQL":
        return call_llm(query, system="You are a MySQL database expert. Give exact queries.")
    elif category == "TESTING":
        return call_llm(query, system="You are a QA automation engineer. Focus on Playwright/edge cases.")
    else:
        return call_llm(query, system="You are a helpful general assistant.")

if __name__ == "__main__":
    output = route_query("Write a Playwright assertion for a hidden modal.")
    print("\n=== FINAL OUTPUT ===\n", output)