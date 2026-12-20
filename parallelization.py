# 3_parallelization.py
from concurrent.futures import ThreadPoolExecutor
from llm import call_llm

def parallel_code_review(code: str) -> str:
    print("=== Starting Parallel Code Review ===")

    tasks = {
        "Security": f"Check this code for security flaws:\n{code}",
        "Performance": f"Check this code for speed/memory issues:\n{code}",
        "Readability": f"Check this code for naming and clarity:\n{code}",
    }

    # Helper for one thread
    def run_single_check(item):
        name, prompt = item
        result = call_llm(prompt, system=f"You are a {name} code reviewer.")
        return name, result

    # Run all 3 calls concurrently
    with ThreadPoolExecutor(max_workers=3) as executor:
        results = dict(executor.map(run_single_check, tasks.items()))

    # Aggregate everything into one report
    report = []
    for name, text in results.items():
        report.append(f"## {name}\n{text}")
    return "\n\n".join(report)

if __name__ == "__main__":
    sample = "def login(u, p): return db.execute(f'SELECT * FROM users WHERE name={u}')"
    print("\n=== COMBINED REPORT ===\n", parallel_code_review(sample))