"""Whose reply to a review counts."""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from answers import answer, approvers  # noqa: E402

BOT = "github-actions[bot]"
NAMES = approvers("# the approvers\n* @Boss @second # both\n/docs @writer\n")


def said(login: str, body: str, edited: bool = False) -> dict:
    return {"user": {"login": login}, "body": body, "created_at": "1", "updated_at": "2" if edited else "1"}


REVIEW_1 = [said(BOT, "## Review scorecard: Hold"), said(BOT, "## Fix list, review 1\n\n1. A")]
REVIEW_2 = [said(BOT, "## Review scorecard: Hold"), said(BOT, "## Fix list, review 2\n\n1. B")]


def test_only_the_approvers_on_the_list_count():
    assert NAMES == {"boss", "second"}
    assert "fix 1" in answer([*REVIEW_1, said("boss", "fix 1")], NAMES)  # also when the approver wrote the app
    assert answer([*REVIEW_1, said("writer", "fix 1")], NAMES).startswith("No approver")
    assert answer([*REVIEW_1, said("boss", "fix 1", edited=True)], NAMES).startswith("No approver")


def test_only_the_latest_review_counts():
    old = [*REVIEW_1, said("boss", "fix 1 (review 1)")]
    assert answer([*old, *REVIEW_2], NAMES).startswith("No approver")
    assert answer([*old, *REVIEW_2, said("boss", "fix 1 (review 1)")], NAMES).startswith("No approver")  # written late, for the old list
    assert "1. B" in answer([*old, *REVIEW_2, said("boss", "fix 1 (review 2)")], NAMES)
    assert "no points to fix" in answer([*old, said(BOT, "## Review scorecard: Accept")], NAMES)


def test_a_fix_list_counts_only_when_the_review_wrote_it():
    assert "9. X" not in answer([*REVIEW_1, said("fde", "## Fix list, review 1\n\n9. X"), said("boss", "fix 1")], NAMES)
    assert "does not count" in answer([REVIEW_1[0], said(BOT, "## Fix list, review 1", edited=True), said("boss", "fix 1")], NAMES)
    assert answer([], NAMES) == "No review has finished yet."
