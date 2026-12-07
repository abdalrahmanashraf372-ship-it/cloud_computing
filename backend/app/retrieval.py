import re
import os

from google.cloud.firestore_v1.base_vector_query import DistanceMeasure
from google.cloud.firestore_v1.vector import Vector

from .ai import Gemini, GroundedAnswer, NO_EVIDENCE
from .db import Source

STOP_WORDS = set("a an and are as at be can define did do does for from how i in is it of on or the to was what when where which who why with you".split())


def keywords(text):
    return set(re.findall(r"[^\W_]{2,}", text.casefold())) - STOP_WORDS


def local_search(collection, question):
    terms = keywords(question)
    if not terms:
        return []
    matches = []
    for snapshot in collection.stream():
        passage = snapshot.to_dict()
        hits = len(terms & keywords(passage["text"]))
        if hits >= min(2, len(terms)):
            matches.append((hits, snapshot.id, passage))
    matches.sort(key=lambda match: (-match[0], match[1]))
    return [passage for _, _, passage in matches[:5]]


def answer_question(collection, question: str, ai: Gemini | None) -> tuple[str, list[Source]]:
    if ai is None:
        excerpts = local_search(collection, question)
        if not excerpts:
            return NO_EVIDENCE, []
        result = GroundedAnswer(answer=f"From the course PDF:\n\n{excerpts[0]['text']} [1]", citation_ids=[1])
    else:
        if not next(collection.limit(1).stream(), None):
            return NO_EVIDENCE, []
        vector = ai.embed(question, query=True)
        nearest = collection.find_nearest(
            vector_field="embedding", query_vector=Vector(vector),
            distance_measure=DistanceMeasure.COSINE, limit=5,
            distance_threshold=float(os.getenv("VECTOR_DISTANCE_THRESHOLD", "0.40")),
        )
        excerpts = [snapshot.to_dict() for snapshot in nearest.stream()]
        if not excerpts:
            return NO_EVIDENCE, []
        if os.getenv("ANSWER_MODE") == "extractive":
            return (
                f"Relevant passage from your course PDF:\n\n{excerpts[0]['text']} [1]",
                [Source.model_validate({**excerpts[0], "citation": 1})],
            )
        result = ai.answer(question, [item["text"] for item in excerpts])
    ids = result.citation_ids
    markers = {int(marker) for marker in re.findall(r"\[(\d{1,4})\]", result.answer)}
    if (not result.answer.strip() or not ids or set(ids) != markers
            or any(index < 1 or index > len(excerpts) for index in ids)):
        return NO_EVIDENCE, []
    sources = [Source.model_validate({**excerpts[index - 1], "citation": index}) for index in sorted(set(ids))]
    return result.answer.strip(), sources
