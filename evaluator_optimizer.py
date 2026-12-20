# 5_evaluator_optimizer.py
from llm import call_llm

def evaluator_optimizer(task: str, criteria: str, max_iterations: int = 3) -> str:
    print(f"=== Starting Evaluator-Optimizer Loop (max {max_iterations} tries) ===")
    draft = ""
    feedback = ""

    for attempt in range(1, max_iterations + 1):
        print(f"\n--- Iteration {attempt} ---")

        # 1. Generator creates or improves the draft
        gen_prompt = f"Task: {task}\n"
        if feedback:
            gen_prompt += f"\nPrevious draft:\n{draft}\n\nFix this feedback:\n{feedback}"
        draft = call_llm(gen_prompt, system="You are a precise writer.")

        # 2. Evaluator grades the draft
        eval_prompt = (
            f"Check this draft against the criteria below.\n"
            f"Criteria: {criteria}\n\n"
            f"Draft:\n{draft}\n\n"
            f"Start your reply with 'PASS' if every criterion is met, "
            f"or 'FAIL' followed by specific improvements."
        )
        verdict = call_llm(eval_prompt, system="You are a strict QA reviewer.")

        # Stop early if it passes
        if verdict.strip().upper().startswith("PASS"):
            print("  -> PASSED! Exiting loop.")
            return draft

        print("  -> FAILED. Passing feedback to next iteration...")
        feedback = verdict

    print("\nReached max iterations; returning latest draft.")
    return draft

if __name__ == "__main__":
    final = evaluator_optimizer(
        task="Explain the Toffoli (CCNOT) gate simply.",
        criteria="Must explain what the 3 qubits do, state it is reversible, and stay under 100 words."
    )
    print("\n=== FINAL DRAFT ===\n", final)