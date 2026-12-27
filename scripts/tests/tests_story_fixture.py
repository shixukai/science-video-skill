"""Synthetic review data for isolated offline tests only."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import story_gate as gate


def reviewed_discourse(data):
    data["discourse_coherence"].update(full_text_bare_read=True, problem_solution_continuity=True,
                                       no_unjustified_mid_body_questions=True)


def fixture(path):
    if not path.exists():
        path.write_text("A synthetic disk moves.", encoding="utf8")
    data = gate.draft(path, path.read_bytes())
    reviewed_discourse(data)
    data.update(author="synthetic author", reviewer="synthetic critic", cold_read=True,
                decision="pass", opening="Synthetic premise", causal_chain="Synthetic sequence",
                payoff="Synthetic ending", possible_misreading="Synthetic ambiguity")
    for i, row in enumerate(data["pauses"], 1):
        row.update(understood=f"synthetic test clause {i}", decision="pass",
                   depends_on=list(range(1, i)))
    gate.review_path(path).write_text(json.dumps(data), encoding="utf8")
    return path
