"""Identify job terms and locate evidence without saving raw document lines."""

import re


# Add a canonical name here and any alternate spellings in ALIASES.
SKILLS = [
    "Cross-browser Testing", "Performance Optimization", "Web Applications", "Web Services",
    "Front-end Development", "Back-end Development", "Full Stack Development", "AJAX", "JSON",
    "XML", "DOM", "HTTP", "API Integration", "AngularJS",
    "Web Design", "MVC", "ASP.NET", "Spring", "Hibernate", "Jenkins",
    "GitLab", "Bitbucket", "GitHub Actions", "Terraform", "Ansible", "Cloud Computing",
    "Test Automation", "Manual Testing", "Regression Testing", "Quality Assurance", "Postman",
    "Troubleshooting", "Requirements Gathering", "Technical Documentation", "Database Design",
    "Relational Databases", "NoSQL", "Oracle", "SQL Server", "Data Engineering", "BigQuery",
    "Snowflake", "Databricks", "Apache Kafka", "Data Warehousing", "Natural Language Processing",
    "Deep Learning", "Generative AI", "PowerPoint", "Microsoft Office", "SAP", "ERP",
    "Accounts Payable", "Accounts Receivable", "Reconciliation", "Financial Reporting",
    "Digital Marketing", "Customer Retention", "Business Development", "Customer Relations",
    "Supply Chain Management", "Operations Management", "Technical Writing", "Risk Analysis",
    "Web Development", "Responsive Design", "Accessibility", "Bootstrap", "Tailwind CSS",
    "Next.js", "jQuery", "Redux", "Sass", "WordPress", "GraphQL",
    "Debugging", "Code Review", "Integration Testing", "Selenium", "Jest", "SDLC",
    "Data Structures", "Algorithms", "OOP", "System Design", "Version Control",
    "Data Cleaning", "Data Modeling", "Business Analysis", "Risk Management",
    "Stakeholder Management", "Market Research", "Lead Generation", "Technical Support",
    "Documentation", "Collaboration", "Adaptability", "Critical Thinking", "Attention to Detail",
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
    "JavaScript": ["JS"], "Vue": ["Vue.js", "VueJS"], "AngularJS": ["Angular.js"],
    "Front-end Development": ["Frontend Development", "Front End Development"],
    "Back-end Development": ["Backend Development", "Back End Development"],
    "Full Stack Development": ["Full-Stack Development", "Fullstack Development"],
    "Cross-browser Testing": ["Cross Browser Testing", "Cross-browser Compatibility"],
    "Test Automation": ["Automated Testing", "Automated Tests"],
    "Web Applications": ["Web Application", "Web Apps", "Web App"],
    "Natural Language Processing": ["NLP"], "Generative AI": ["GenAI"],
    "Quality Assurance": ["QA"], "Apache Kafka": ["Kafka"],
    "CI/CD": ["CI CD", "Continuous Integration and Continuous Delivery"],
    "Unit Testing": ["Unit Tests"], "Communication": ["Communication Skills"],
    "Teamwork": ["Team Work"], "Collaboration": ["Collaborative", "Collaborated"],
    "HTML": ["HTML5"], "CSS": ["CSS3"], "Next.js": ["NextJS"],
    "Tailwind CSS": ["TailwindCSS", "Tailwind"], "Express": ["Express.js", "ExpressJS"],
    "Responsive Design": ["Responsive Web Design", "Responsive Websites"],
    "Accessibility": ["WCAG"], "Code Review": ["Code Reviews"],
    "SDLC": ["Software Development Life Cycle", "Software Development Lifecycle"],
    "OOP": ["Object Oriented Programming", "Object-Oriented Programming"],
    "React": ["React.js", "ReactJS"], "Node.js": ["NodeJS", "Node JS"],
    "REST API": ["REST APIs", "RESTful API", "RESTful APIs"],
    "AWS": ["Amazon Web Services"], "PostgreSQL": ["Postgres"],
    "Kubernetes": ["K8s"], "GCP": ["Google Cloud Platform"],
    "Machine Learning": ["ML"], "Power BI": ["PowerBI"],
    "Problem Solving": ["Problem-solving"], "Scikit-learn": ["sklearn"],
    "UX": ["User Experience"], "UI": ["User Interface"],
}


GENERAL = {"Agile", "Communication", "Leadership", "Teamwork", "Problem Solving",
           "Time Management", "Collaboration", "Adaptability", "Critical Thinking", "Attention to Detail"}
ACTION = re.compile(
    r"\b(built|created|developed|managed|led|designed|increased|reduced|improved|delivered|"
    r"implemented|automated|launched|coordinated|trained|analyzed|organized|supported|taught|"
    r"resolved|optimized|maintained|tested|deployed|integrated|refactored|saved|mentored|wrote|debugged|migrated|configured|streamlined|processed|"
    r"negotiated|sold|prepared|audited|collaborated)\b", re.I)


# Match longer aliases first so "Node JS" is one term. Compile once per process.
NAMES = {term.lower(): name for name in SKILLS for term in [name, *ALIASES.get(name, [])]}


def pattern(terms):
    choices = "|".join(re.escape(t) for t in sorted(terms, key=len, reverse=True))
    return re.compile(r"(?<![\w@.])(?:" + choices + r")(?!\w)")


VOCABULARY = pattern(NAMES)
LINK = re.compile(r"(?<!\S)\S+@\S+|(?:https?://|www\.|github\.com/|linkedin\.com/)\S+", re.I)


def normalize(text):
    return " ".join(text.lower().replace("‑", "-").replace("–", "-").split())


def skills(text):
    clean = normalize(LINK.sub(" ", text))
    return {NAMES[m.group().lower()] for m in VOCABULARY.finditer(clean)}


HEADINGS = {
    "Experience": r"(?:(?:work|professional|relevant|industry|workplace)\s+)?experience|employment(?: history)?|internships?",
    "Projects": r"(?:(?:personal|academic|key|selected|technical)\s+)?projects?",
    "Skills": r"(?:(?:technical|core|key|professional|soft|hard)\s+)?skills|core competencies|technologies|tech stack",
    "Education": r"education(?:al qualifications)?|qualifications|academic background",
    "Summary": r"(?:professional |career )?(?:summary|objective|profile)",
    "Certifications": r"certifications?|certificates|licenses",
    "Other": r"interests|awards|languages|hobbies|references|achievements",
}
SECTION = re.compile("|".join(f"(?P<{key}>{expr})" for key, expr in HEADINGS.items()), re.I)
WORK = {"Experience", "Projects"}
WEIGHTS = {"Required": 3, "Listed": 2, "Preferred": 1}
OPTIONAL = re.compile(r"\b(preferred|optional|nice[- ]to[- ]have|good[- ]to[- ]have|bonus|a plus|desirable|not required)\b")
MANDATORY = re.compile(r"\b(required|requirements?|must(?:[- ]have)?|mandatory|essential|minimum qualifications|basic qualifications)\b")
RESET = re.compile(r"^(responsibilities|about (us|the role)|what you.ll do|duties|skills|qualifications|benefits|job description)\b")
SPLIT = re.compile(r"[;\n]|[.!?]\s+|,\s*(?=(?:preferred|required|optional|must[- ]have|nice to have)\b)|"
                   r"(?:(?<=required)|(?<=preferred))(?:,\s*|\s+(?:but|and)\s+)")
METRIC = re.compile(r"(?<!\w)\d[\d,.]*\+?\s*(?:%|ms\b|(?:seconds|minutes|records|transactions|tickets|pages|users|hours|clients|customers|requests|days|people|students|patients|orders|reports|tests|issues|projects|accounts|employees|applications)\b)", re.I)


def choices(clause, scan):
    """Combine adjacent alternatives so Python or Java counts as a single requirement."""
    group = set()
    end = 0
    for start, stop, name in scan(clause):
        if group and clause[end:start].strip() != "or":
            yield tuple(sorted(group))
            group.clear()
        group.add(name)
        end = stop
    if group:
        yield tuple(sorted(group))


def job_terms(job, scan):
    """Inherit priority from a heading until a new section. Keep the highest priority occurrence."""
    terms = {}
    heading = "Listed"
    for number, raw in enumerate(job.splitlines(), 1):
        line = normalize(raw).lstrip(" •*-#")
        if RESET.match(line):
            heading = "Listed"
        for clause in SPLIT.split(line):
            clause = clause.strip()
            label = OPTIONAL.search(clause) or MANDATORY.search(clause)
            priority = heading
            if label:
                priority = "Preferred" if label.re is OPTIONAL else "Required"
                suffix = clause[label.end():].strip(" :-.")
                if suffix in {"", "skills", "qualifications", "experience", "technologies"} and not scan(clause):
                    heading = priority
                elif ":" in clause and label.start() < clause.index(":"):
                    heading = priority
            for key in choices(clause, scan):
                if key not in terms or WEIGHTS[priority] > WEIGHTS[terms[key]["priority"]]:
                    terms[key] = {"priority": priority, "job_line": number}
    return terms


def resume_index(resume, scan):
    """Keep section and line references, never copies of resume lines."""
    hits, headings, actions, measured, dated = {}, {}, [], [], []
    section = "Resume"
    for number, raw in enumerate(resume.splitlines(), 1):
        line = normalize(LINK.sub(" ", raw)).lstrip(" •*-#")
        heading = SECTION.match(line)
        if heading and re.match(r"^(?:$|\s*[:|–-]|\s+(?:19|20)\d{2}\b)", line[heading.end():]):
            section = heading.lastgroup
            headings.setdefault(section, number)
        if section in WORK and re.search(r"\b(?:19|20)\d{2}\b", line):
            dated.append(number)
        for sentence in re.split(r"[.!?;]\s+", line):
            action = ACTION.search(sentence) and section in WORK | {"Resume", "Summary"}
            metric = bool(action and METRIC.search(sentence))
            if action:
                actions.append((section, number))
                if metric:
                    measured.append(number)
            for _, _, name in scan(sentence):
                shown = bool(action and section in WORK)
                previous = hits.get(name, {})
                if not previous or (shown and (not previous["shown"] or (metric and not previous["measured"]))):
                    hits[name] = {"section": section, "line": number, "shown": shown, "measured": metric}
    return hits, headings, actions, measured, dated


def scanner(job, extra):
    """Accept up to ten user-selected phrases present verbatim in this posting."""
    phrases = {}
    clean_job = normalize(LINK.sub(" ", job))
    for entry in extra.split(","):
        term = " ".join(entry.split())
        key = normalize(term)
        if not key:
            continue
        if not re.fullmatch(r"[\w.+#/-][\w .+#/-]{0,47}", term) or not pattern([key]).search(clean_job):
            raise ValueError("Use short extra keywords exactly as written in the job posting, separated by commas.")
        if key not in NAMES:
            phrases[key] = term
    if len(phrases) > 10:
        raise ValueError("Include at most 10 additional keywords.")
    names = NAMES | phrases
    lookup = pattern(names) if phrases else VOCABULARY

    def scan(text):
        return [(m.start(), m.end(), names[m.group()]) for m in lookup.finditer(text)]

    return scan


def compare(job, resume, extra=""):
    scan = scanner(job, extra)
    terms = job_terms(LINK.sub(" ", job), scan)
    hits, headings, actions, measured, dated = resume_index(resume, scan)
    rows = []
    for group, info in terms.items():
        found = [name for name in group if name in hits]
        best = max(found, key=lambda name: hits[name]["shown"], default=None)
        hit = hits.get(best, {})
        status = "shown" if hit.get("shown") else "mentioned" if hit else "missing"
        rows.append({**info, **hit, "name": " or ".join(group), "matched": best, "status": status})
    rows.sort(key=lambda row: (-WEIGHTS[row["priority"]], ["missing", "mentioned", "shown"].index(row["status"]), row["name"]))
    weight = sum(WEIGHTS[row["priority"]] for row in rows)
    points = {"shown": 100, "mentioned": 60, "missing": 0}
    earned = sum(WEIGHTS[row["priority"]] * points[row["status"]] for row in rows)
    limited = len(rows) < 3 or all(set(group) <= GENERAL for group in terms)
    review = {
        "rows": rows,
        "evidence": None if limited else round(earned / weight),
        "headings": headings,
        "manual": [],
    }
    for label, regex, advice in [
        ("Experience length", r"\b\d+\+?\s*(?:years?|yrs?)\b", "Compare the requested duration with your dated roles. Exclude overlapping months."),
        ("Education", r"\b(?:degree|bachelor|master|phd|b\.?tech|b\.?sc)\b", "Check the field and level against your Education section. Look for equivalent experience options."),
        ("Certification", r"\b(?:certification|certified|licen[cs]e)s?\b", "Check the credential name and validity. List only credentials you hold."),
    ]:
        for number, line in enumerate(job.splitlines(), 1):
            if re.search(regex, line, re.I):
                review["manual"].append({"label": label, "line": number, "advice": advice})
                break
    return review, hits, actions, measured, dated
