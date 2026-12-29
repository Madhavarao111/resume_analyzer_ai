"""Transparent local scoring. Optional Gemini coaching never changes the score."""

import re

from matching import GENERAL, WORK, compare, skills


# Give the reader a concrete task to describe, without assuming they performed it.
TASKS = {
    "Web Development": "the feature you shipped, the stack you used and what changed for users",
    "Web Applications": "a user flow you built, the systems it connected and the outcome",
    "Web Design": "a design decision, how you tested it and what changed for users",
    "Responsive Design": "a layout issue, the breakpoints you changed and devices you checked",
    "Accessibility": "a keyboard or screen reader issue you fixed and how you tested the change",
    "Cross-browser Testing": "the browsers you compared and one compatibility bug you fixed",
    "Performance Optimization": "a bottleneck, the fix and a before-and-after measurement",
    "Debugging": "the symptom, how you isolated its cause and the regression test you added",
    "Code Review": "a defect you caught in a pull request and the change you recommended",
    "Unit Testing": "an edge case you covered and the behavior the test protects",
    "API Integration": "the service you connected and what happens when a request fails",
    "Java": "a class or service you implemented and how you tested its behavior",
    "FastAPI": "a route you implemented, the request validation and a test case",
    "Flask": "a route you implemented, the data it handled and how you tested it",
    "PostgreSQL": "a schema or query you changed and the effect on reliability or speed",
    "TypeScript": "a type or interface you added and the error it helped prevent",
    "Node.js": "a backend operation you implemented and how you handled failures",
    "Teamwork": "your part in a shared deliverable and how you coordinated with teammates",
    "Collaboration": "the teams involved, the decision you helped reach and the outcome",
    "Python": "a script you wrote, the manual step it replaced and how much work it saved",
    "SQL": "a query you wrote, the tables it joined and the decision it supported",
    "React": "a component you built, the state it managed and what users could do with it",
    "JavaScript": "an interaction you implemented and how you handled errors or slow responses",
    "HTML": "the page you structured and how you made its forms or navigation accessible",
    "CSS": "a layout you adapted for mobile and the screen sizes you tested",
    "Docker": "the service you containerized and how you verified a reproducible build",
    "AWS": "the AWS service you used, what you deployed and how you monitored it",
    "Git": "a branch or pull request you managed and how your team reviewed changes",
    "REST API": "an endpoint you built or consumed and how you tested it",
    "Excel": "the workbook you automated, the formula or pivot table and who used it",
    "Sales": "the accounts you handled and a verified change in conversions or retention",
    "Agile": "a sprint you contributed to and the feature your team shipped",
    "Problem Solving": "a problem you diagnosed, the fix you chose and how you verified it",
    "Communication": "who needed the information, what you explained and the decision that followed",
}


def next_step(row):
    name = row["matched"] or row["name"]
    task = TASKS.get(name, "a task involving this skill, your contribution and the outcome")
    if row["status"] == "shown":
        if row["measured"]:
            return "An action and a figure appear together. Verify that the number explains the result or scale."
        return f"Strengthen this line by explaining {task}."
    if row["status"] == "missing":
        return f"If you have used {name}, describe {task} in Experience or Projects."
    return f"In a work or project bullet, describe {task}."


def analyze_resume(resume, job, extra=""):
    review, hits, actions, measured, dated = compare(job, resume, extra)
    rows = review["rows"]
    for row in rows:
        row["advice"] = next_step(row)
    found = sorted(row["name"] for row in rows if row["matched"])
    missing = sorted(row["name"] for row in rows if not row["matched"])
    headings = review["headings"]
    strengths, improvements = [], []

    def check(passed, positive, section, title, advice):
        if passed:
            strengths.append(positive)
            return 1
        improvements.append({"section": section, "title": title, "description": advice})
        return 0

    gaps = [row for row in rows if row["status"] != "shown"]
    if gaps:
        top = gaps[0]
        location = f"{top['section']} · line {top['line']}" if top["matched"] else "Experience or Projects"
        title = "Show how you used " if top["matched"] else "Check the gap in "
        improvements.append({"section": location, "title": title + (top["matched"] or top["name"]),
                             "description": top["advice"]})

    structure = check(
        re.search(r"[\w.+-]{1,64}@[\w.-]{1,253}\.\w+", resume), "An email address is readable.",
        "Contact", "Add a contact email", "Put a readable email near your name in the main document text."
    )
    structure += check(
        "Skills" in headings or "Education" in headings, "A Skills or Education section was detected.",
        "Skills", "Make your skills easy to find", "Use a Skills heading followed by tools you actually use."
    )
    structure *= 50
    experience = check(
        WORK.intersection(headings), "A work or project section was detected.",
        "Experience or Projects", "Label your work", "Use an Experience or Projects heading above your contributions."
    )
    experience += check(
        dated, "A year appears under Experience or Projects.",
        "Experience or Projects", "Add a timeline", "Add month and year ranges beside each role or project."
    )
    applied = sorted(name for name, hit in hits.items() if hit["shown"])
    experience += check(
        applied, "Skills paired with actions in work or projects include " + ", ".join(applied[:5]) + ".",
        "Experience or Projects", "Connect a skill to a task",
        "Put the tool and your action in one bullet under the role where you used it."
    )
    experience = round(100 * experience / 3)
    target = next(((s, n) for s, n in actions if n not in measured), None)
    location = f"{target[0]} · line {target[1]}" if target else "Experience or Projects"
    content = check(
        measured, "An action and a measure of scale appear together.",
        location, "Quantify a result", "Add a verified measure such as requests served or time saved. If unavailable, explain who benefited and how."
    )
    content += check(
        actions, "An action verb describes a contribution.",
        "Experience or Projects", "Start with your contribution",
        "Replace a duty such as “Responsible for reports” with a specific action and its audience."
    )
    content *= 50

    coverage = 0
    if rows:
        summary = f"Your resume mentions {len(found)} of {len(rows)} skills or alternatives identified in this job."
    else:
        summary = "No skills from our list were recognized in this job description."
    if review["evidence"] is None:
        summary += " Too few specific requirements were detected. Skill coverage is excluded from this score."
        overall = round((structure + experience + content) / 3)
    else:
        coverage = round(100 * len(found) / len(rows))
        overall = round((50 * review["evidence"] + 20 * experience + 15 * structure + 15 * content) / 100)
        required_gaps = [row["name"] for row in gaps if row["priority"] == "Required" and not row["matched"]]
        if required_gaps:
            summary += " Missing required terms include " + ", ".join(required_gaps[:3]) + "."

    # Prioritize a skill that still needs a concrete example.
    tool = next((row["matched"] for row in gaps + rows if row["matched"] and row["matched"] not in GENERAL), "[tool or method]")
    drafts = {
        "SQL": "Wrote a SQL query joining [tables] to answer [question], helping [team] decide [next step].",
        "Python": "Automated [manual step] with Python, reducing [time or errors] from [before] to [after].",
        "React": "Built [component] in React so [users] could [task], verified through [test or feedback].",
        "JavaScript": "Implemented [interaction] in JavaScript and handled [edge case] so users could [outcome].",
        "HTML": "Structured [page] with semantic HTML so [users] could [task], verified with [test].",
        "CSS": "Adapted [layout] with CSS for [screen sizes], resolving [specific display issue].",
        "Git": "Reviewed [change] through a Git pull request and resolved [issue] before [release].",
    }
    draft = drafts.get(tool, f"[Action verb] [specific task] using {tool} for [audience], resulting in [verified outcome].")
    improvements.append({"kind": "draft", "title": "Draft a stronger bullet",
                         "description": draft})

    # Preserve the existing SQLite report fields for older accounts.
    return {
        "overall_score": overall,
        "ats_score": structure,
        "experience_score": experience,
        "content_score": content,
        "skills_score": coverage,
        "skills_found": found,
        "skills_missing": missing,
        "keywords": sorted(found + missing),
        "review": review,
        "summary": summary,
        "strengths": strengths,
        "improvements": improvements,
        "quick_wins": [],
        "job_fit_reason": "Limited coverage" if review["evidence"] is None else "Detailed review",
    }
