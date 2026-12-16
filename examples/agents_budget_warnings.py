import os

from openai import OpenAI
from openai.types.beta import AgentSessionBudgetConsumedPercentageEvent


def print_budget_warning(event: AgentSessionBudgetConsumedPercentageEvent) -> None:
    limit = event.spend_control.limit
    print(
        f"Session {event.session_id} crossed {event.threshold_percentage}% of its "
        f"{event.spend_control.currency.upper()} {limit // 100}.{limit % 100:02d} limit"
    )


client = OpenAI()
session_id = os.environ["OPENAI_AGENT_SESSION_ID"]

with client.beta.agents.sessions.stream(
    session_id,
    input="Summarize the latest progress in one sentence.",
).with_result_collection() as stream:
    for event in stream:
        # Check event.type because the SDK can assign a known class to an unfamiliar event.
        if event.type == "agent.session.budget_consumed_percentage":
            print_budget_warning(event)
    result = stream.get_final_result()

print(result.output_text)
