# 4_orchestrator_workers.py
import json
from concurrent.futures import ThreadPoolExecutor
from llm import call_llm

def orchestrator_workers(goal: str) -> str:
    print(f"=== Orchestrating Goal: '{goal}' ===")

    # 1. Orchestrator dynamically breaks down the task
    plan_raw = call_llm(
        prompt=(
            f"Break this goal into 3 independent subtasks.\n"
            f"Return strictly a JSON array of strings.\nGoal: {goal}"
        ),
        system="You are a task planner. Output valid JSON only."
    )

    try:
        subtasks = json.loads(plan_raw)
    except json.JSONDecodeError:
        # Fallback so mock mode still demonstrates the full pipeline
        subtasks = [
            f"Explain the theory behind: {goal}",
            f"Write the core Python logic for: {goal}",
            f"Create test cases for: {goal}",
        ]
    print(f"  -> Planned {len(subtasks)} subtasks:")
    for i, st in enumerate(subtasks, 1):
        print(f"     {i}. {st}")

    # 2. Workers execute each subtask concurrently
    def worker(subtask: str) -> str:
        return call_llm(subtask, system="You are a specialist worker. Finish only this subtask.")

    with ThreadPoolExecutor(max_workers=len(subtasks)) as executor:
        worker_results = list(executor.map(worker, subtasks))

    # 3. Synthesizer combines all worker outputs into one final answer
    joined = "\n\n".join(
        f"Subtask: {st}\nOutput: {res}"
        for st, res in zip(subtasks, worker_results)
    )
    final_deliverable = call_llm(
        prompt=f"Combine these completed subtasks into one clean guide for '{goal}':\n{joined}",
        system="You are a lead editor synthesizing team outputs."
    )
    return final_deliverable

if __name__ == "__main__":
    print("\n=== FINAL SYNTHESIS ===\n", orchestrator_workers("Build a DES payroll encryption demo"))