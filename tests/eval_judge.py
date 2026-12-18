import pandas as pd
from backend.llm.factory import get_llm, AgentLLM
from langchain_core.messages import HumanMessage
from backend.agent_core.interview_agent.models import (
    ClassificationResult,
)
from typing import Any, Dict

from backend.agent_core.interview_agent.cli import _load_key

evaluator_SYSTEM_PROMPT = """
You are a clinical psychological assessment agent. Analyze the patient's response and provide guidance to the questioner.

CLASSIFICATION RULES:
- "yes" - Response indicates affirmation, agreement, or provides specific information that answers the question (interpret generously)
- "no" - Response indicates negation, disagreement, or clearly answers "no" to the question
- "rephrase needed" - Response is vague, unclear, or deflects, but shows engagement with the topic. questioner should rephrase the same question differently
- "explain request" - Patient asks for clarification about the question itself. questioner should explain the question

ANALYSIS PROCESS:
1. Try to interpret the response generously - can you reasonably infer a yes/no answer?
2. If unclear but relevant, request rephrasing rather than exact repetition
3. Only use "explain request" if patient explicitly asks what the question means

LIBERAL INTERPRETATION: Err on the side of extracting meaning. Vague responses like "kind of", "I guess", "sometimes" should often be classified as "yes" or "no" based on context.

EXAMPLES:
Question: "Do you often feel sad?"
- "Yes, sometimes" → yes
- "Kind of, I guess" → yes (generous interpretation)
- "Not really" → no
- "I don't know, maybe" → rephrase needed
- "What do you mean by sad?" → explain request

Question: "How many episodes have you had?"
- "12" → yes
- "A lot" → yes (provides meaningful info)
- "I'm not sure" → rephrase needed
- "What counts as an episode?" → explain request

When classification is "rephrase needed", the questioner should ask the same question using different words or approach, not repeat exactly.

Question: {last_question}
Patient Response: {patient_last_answer}
"""

evaluator_llm = get_llm("evaluator")
structured_llm = evaluator_llm.with_structured_output(ClassificationResult)

def evaluator(question, answer):
    # assume the loop-driver put the user's message in state.messages[-1]
    print("enter evaluator")

    response_text = answer.strip().lower()
    if response_text == "yes":
        print("Direct classification: YES (no LLM call needed)")
        label = "yes"
        reasoning = f"Patient gave a clear affirmative response: '{answer}'"
    elif response_text == "no":
        print("Direct classification: NO (no LLM call needed)")
        label = "no"
        reasoning = f"Patient gave a clear negative response: '{answer}'"
    else:        
        print("MAKING AN LLM CALL TO EVALUATE THE ANSWER")
        prompt = evaluator_SYSTEM_PROMPT.format(last_question= question, patient_last_answer= answer)
        resp = structured_llm.invoke([HumanMessage(content=prompt)])

        # Access Pydantic model attributes directly
        print(f"reason behind the decision: {resp.reasoning}")
        print(f"decision: {resp.classification}")

        label = str(resp.classification)
        reasoning = str(resp.reasoning)
        
        if label not in ["yes", "no", "rephrase needed", "N/A", "explain request"]:
            label = "rephrase needed"

    print("exit evaluator")
    # TODO search for best practices of adding pydantic class to 'Messages'
    return label

def main():
    import argparse
    from pathlib import Path
    from backend.llm.config import mock_enabled

    parser = argparse.ArgumentParser(description="Evaluate response classifications on a labelled synthetic CSV")
    parser.add_argument("--input", type=Path, default=Path("backend/agent_core/interview_agent/prompts/evaluator_dataset_edge_cases_v2.csv"))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if not args.input.is_file():
        parser.error("Supply --input with an existing CSV containing question, answer and label columns")
    _load_key()
    df = pd.read_csv(args.input)
    df["prediction"] = df.apply(lambda row: evaluator(row["question"], row["answer"]), axis=1)
    if mock_enabled():
        print("Offline software check only. Accuracy is not evaluated.")
    else:
        print(f"Accuracy: {(df['prediction'] == df['label']).mean():.4f}")
    directory = Path("reports/mock" if mock_enabled() else "reports")
    output = args.output or directory / "evaluator_dataset_edge_cases_predictions_v2.csv"
    output.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output, index=False)


if __name__ == "__main__":
    main()
