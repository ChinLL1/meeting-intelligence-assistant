from concurrent.futures import ThreadPoolExecutor

from src.schemas import ProcessResponse

from .actionItem_extractor import extract_actionItem
from .decision_extractor import extract_decision
from .summary_extractor import generate_summary
from .topic_extractor import extract_topics


def process_meeting(meeting_id: int, transcript: str) -> ProcessResponse:
    """Run every meeting-analysis extractor against one transcript."""

    # Each extractor reads the same transcript and has no dependency on the
    # others, so they can run concurrently rather than waiting one-by-one.
    with ThreadPoolExecutor(max_workers=4) as executor:
        summary_task = executor.submit(generate_summary, transcript)
        action_items_task = executor.submit(extract_actionItem, transcript)
        decisions_task = executor.submit(extract_decision, transcript)
        topics_task = executor.submit(extract_topics, transcript)

        return ProcessResponse(
            meeting_id=meeting_id,
            summary=summary_task.result(),
            action_items=action_items_task.result(),
            decisions=decisions_task.result(),
            topics=topics_task.result(),
        )
