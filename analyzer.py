"""Local scoring for both guest and saved reports. Gemini supplies optional advice separately."""

import re


# Add a canonical name here and any alternate spellings in ALIASES.
SKILLS = [
    "Python", "Java", "JavaScript", "TypeScript", "C++", "C#", ".NET", "HTML",
    "CSS", "React", "Angular", "Vue", "Node.js", "Express", "Flask", "Django",
    "FastAPI", "Spring Boot", "PHP", "Ruby", "Kotlin", "Swift", "Rust", "Golang",
    "SQL", "PostgreSQL", "MySQL", "MongoDB", "Redis", "Docker", "Kubernetes",
    "AWS", "Azure", "GCP", "Git", "GitHub", "Linux", "CI/CD", "REST API",
    "Microservices", "Unit Testing", "Agile", "Scrum", "Jira", "Excel", "Power BI",
    "Tableau", "Pandas", "NumPy", "Machine Learning", "Data Analysis", "Statistics",
    "TensorFlow", "PyTorch", "Data Visualization", "ETL", "Spark", "Scikit-learn",
    "Figma", "UX", "UI", "Photoshop", "Illustrator", "User Research", "Prototyping",
    "SEO", "Google Analytics", "Salesforce", "CRM", "Sales", "Marketing",
    "Content Writing", "Copywriting", "Social Media", "Email Marketing", "HubSpot",
    "Accounting", "Auditing", "Budgeting", "Forecasting", "Financial Modeling",
    "QuickBooks", "Payroll", "Recruitment", "Project Management", "Product Management",
    "Customer Service", "Customer Support", "Conflict Resolution", "Negotiation",
    "Communication", "Leadership", "Teamwork", "Problem Solving", "Public Speaking",
    "Time Management", "Inventory Management", "Logistics", "Procurement", "AutoCAD",
    "Patient Care", "CPR", "First Aid", "Lesson Planning", "Classroom Management",
]
ALIASES = {
    "React": ["React.js", "ReactJS"], "Node.js": ["NodeJS", "Node JS"],
    "REST API": ["REST APIs", "RESTful API", "RESTful APIs"],
    "AWS": ["Amazon Web Services"], "PostgreSQL": ["Postgres"],
    "Kubernetes": ["K8s"], "GCP": ["Google Cloud Platform"],
    "Machine Learning": ["ML"], "Power BI": ["PowerBI"],
    "Problem Solving": ["Problem-solving"], "Scikit-learn": ["sklearn"],
    "UX": ["User Experience"], "UI": ["User Interface"],
}


def skills(text):
    """Match whole terms so JavaScript and MySQL don't imply Java and SQL."""
    text = " ".join(text.lower().split())
    found = set()
    for name in SKILLS:
        for term in [name, *ALIASES.get(name, [])]:
            pattern = r"(?<!\w)" + re.escape(term.lower()) + r"(?!\w)"
            if re.search(pattern, text):
                found.add(name)
                break
    if re.search(r"(?<![\w.])js\b", text.replace("node js", "node.js")):
        found.add("JavaScript")
    return found


def analyze_resume(resume, job):
    required = skills(job)
    present = skills(resume)
    found = sorted(required & present)
    missing = sorted(required - present)
    strengths, improvements = [], []

    def check(pattern, positive, title, advice):
        """Each category consists of two equally weighted text checks."""
        if re.search(pattern, resume, re.I | re.M):
            strengths.append(positive)
            return 50
        improvements.append({"title": title, "description": advice})
        return 0

    if missing:
        improvements.append({
            "title": "Show relevant skills in context",
            "description": f"Review {', '.join(missing[:4])}. For a skill you’ve used, write "
                           "“Used [skill] to [action], resulting in [outcome].” Leave out skills you haven’t used."
        })

    structure = check(
        r"[\w.+-]+@[\w.-]+\.\w+", "An email address is visible.",
        "Check your contact details", "Include a readable email address near your name."
    )
    structure += check(
        r"^\s*(technical skills|skills|education|qualifications|core competencies)\b",
        "A skills or education heading makes your background easy to scan.",
        "Make sections easier to find", "Use a clear Skills or Education heading on its own line."
    )
    experience = check(
        r"^\s*((work |professional |relevant )?experience|(personal |academic )?projects?|employment|internships?)\b",
        "Your experience or projects have a dedicated section.",
        "Highlight your work", "Add an Experience or Projects section with your role and contributions."
    )
    experience += check(
        r"\b(?:19|20)\d{2}\b", "The text includes a calendar year.",
        "Include dates", "Add month and year ranges to roles and projects so readers can follow your timeline."
    )
    example = f" using {found[0]}" if found else ""
    content = check(
        r"(?<!\w)\d[\d,.]*\+?\s*(%|users\b|hours\b|clients\b|customers\b|requests\b|days\b|people\b|students\b|patients\b)",
        "The text includes a percentage or a measure of scale.",
        "Quantify a result",
        f"Pick a task{example} and show what changed. Try “Reduced [task] from [before] to [after]” using verified figures."
    )
    content += check(
        r"\b(built|created|developed|managed|led|designed|increased|reduced|improved|delivered|"
        r"implemented|automated|launched|coordinated|trained|analyzed|organized|supported|taught|resolved)\b",
        "Your wording includes action verbs.",
        "Start with your contribution",
        "Replace “Responsible for…” with an action, such as “Managed [process] for [team]”."
    )

    scores = [structure, experience, content]
    coverage = 0
    if required:
        coverage = round(100 * len(found) / len(required))
        scores.append(coverage)
        summary = f"Your resume mentions {len(found)} of {len(required)} skills recognized in the job description."
    else:
        summary = "No skills from our list were recognized in this job description. Skill coverage is excluded from the score."

    # Preserve the existing SQLite report fields for older accounts.
    return {
        "overall_score": round(sum(scores) / len(scores)),
        "ats_score": structure,
        "experience_score": experience,
        "content_score": content,
        "skills_score": coverage,
        "skills_found": found,
        "skills_missing": missing,
        "keywords": sorted(required),
        "summary": summary,
        "strengths": strengths,
        "improvements": improvements,
        "quick_wins": [],
        "job_fit_reason": "Text checks",
    }
