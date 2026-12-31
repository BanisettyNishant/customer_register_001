"""The answer to the latest review: which points may be fixed. Run: python flywheel.py answers

An approver is a GitHub login on the "*" line of .github/CODEOWNERS on the main branch at GitHub. The copy in this folder does not count.
"""

import json
import re
import subprocess
import sys


def gh(*command: str) -> str:
    result = subprocess.run(["gh", *command], capture_output=True, text=True, encoding="utf-8")
    if result.returncode:
        sys.exit(f"Stopped: GitHub gave no answer to 'gh {' '.join(command)}'. {result.stderr.strip()}")
    return result.stdout


def approvers(codeowners: str) -> set[str]:
    lines = [line.split("#")[0].split() for line in codeowners.splitlines()]
    return {name[1:].lower() for words in lines if words[:1] == ["*"] for name in words[1:] if name.startswith("@")}


def answer(comments: list[dict], names: set[str]) -> str:
    """The fix list of the latest review and the approvers' replies that count for it. Comments come oldest first."""
    by_review = [one["user"]["login"] == "github-actions[bot]" for one in comments]
    last = lambda title: max((at for at, one in enumerate(comments) if by_review[at] and one["body"].startswith(title)), default=-1)
    listed = last("## Fix list")
    if last("## Review scorecard") == -1:
        return "No review has finished yet."
    if listed < last("## Review scorecard"):
        return "The latest review has no points to fix. Older fix lists and replies no longer count."
    # GitHub lets everyone with write access edit another person's comment, so an edited one does not count
    edited = lambda one: one["updated_at"] != one["created_at"]
    if edited(comments[listed]):
        return "The fix list was edited after the review wrote it, so it does not count. The review has to run again."
    number = re.match(r"## Fix list, review (\d+)", comments[listed]["body"])
    other = lambda one: number and any(said != number[1] for said in re.findall(r"\(review (\d+)\)", one["body"]))  # answers another review
    replies = [one for one in comments[listed + 1:] if one["user"]["login"].lower() in names and not edited(one) and not other(one)]
    return "\n\n".join([comments[listed]["body"], *(f"## Reply of the approver {one['user']['login']}\n\n{one['body']}" for one in replies)]
                       if replies else ["No approver has answered the latest review yet."])


def main() -> None:
    pull = json.loads(gh("pr", "view", "--json", "number,state,statusCheckRollup"))
    if pull["state"] != "OPEN":
        sys.exit("No pull request is open for this branch.")
    if any(one.get("workflowName") == "Review scorecard" and one.get("status") != "COMPLETED" for one in pull["statusCheckRollup"]):
        sys.exit("The review is still running.")
    names = approvers(gh("api", "repos/{owner}/{repo}/contents/.github/CODEOWNERS", "-H", "Accept: application/vnd.github.raw+json"))
    pages = json.loads(gh("api", f"repos/{{owner}}/{{repo}}/issues/{pull['number']}/comments?per_page=100", "--paginate", "--slurp"))
    sys.stdout.reconfigure(encoding="utf-8")
    print(answer([one for page in pages for one in page], names))
