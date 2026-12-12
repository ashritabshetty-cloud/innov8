"""Summary metrics for persisted SimPy scenarios."""

def summarize(outcomes: list[dict]) -> dict:
    completed = len(outcomes)
    return {
        "workloads_completed": completed,
        "deadline_violations": sum(not item.get("sla_met", False) for item in outcomes),
        "average_completion_hours": round(sum(item.get("finish_hour", 0) - item.get("arrival_hour", 0) for item in outcomes) / completed, 2) if completed else 0.0,
    }
