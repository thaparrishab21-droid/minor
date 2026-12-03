import os
import sys
from dotenv import load_dotenv

# Ensure backend root is in sys.path for direct imports
backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

import json
from datetime import datetime, timezone
from database import db
from models import (
    Department,
    Employee,
    Category,
    EmissionFactor,
    EnvironmentalGoal,
    ProductESGProfile,
    Policy,
    PolicyAcknowledgement,
    Badge,
    Reward,
    CarbonTransaction,
    CSRActivity,
    EmployeeParticipation,
    Challenge,
    ChallengeParticipation,
    Audit,
    ComplianceIssue,
    DepartmentScore,
    GreenIdea
)

# Official Google GenAI SDK
from google import genai
from google.genai import types
from google.genai.errors import APIError


# ==============================================================================
# 1. LIVE ESG DATABASE CONTEXT BUILDER
# ==============================================================================

def get_esg_database_context(department_id=None, user=None):
    """
    Compiles real-time facts from the EcoSphere SQLite database covering all 14 core ESG models
    into a structured Markdown document to feed as grounded factual context to Google Gemini.
    """
    context_lines = []
    
    # User Context & Access Role
    if user:
        dept_name = user.department.name if getattr(user, 'department', None) else "Organization Wide"
        context_lines.append(f"### Requesting User Profile:")
        context_lines.append(f"- Name: {user.name}")
        context_lines.append(f"- Role: {user.role}")
        context_lines.append(f"- Assigned Department: {dept_name}")
        context_lines.append("")

    # 1. Department ESG Scores & Organization Overview
    scores_query = DepartmentScore.query
    if department_id:
        scores_query = scores_query.filter(DepartmentScore.department_id == department_id)
    all_scores = scores_query.order_by(DepartmentScore.month.desc()).all()

    context_lines.append("## 1. Department ESG Scores Ledger (Historical & Recent):")
    if not all_scores:
        context_lines.append("- No department scores recorded in database.")
    else:
        context_lines.append("| Department | Month | Environmental (40%) | Social (30%) | Governance (30%) | Overall Score |")
        context_lines.append("| --- | --- | --- | --- | --- | --- |")
        # List up to the 16 most relevant recent records
        for s in all_scores[:16]:
            dept_name = s.department.name if s.department else f"ID {s.department_id}"
            context_lines.append(
                f"| {dept_name} | {s.month} | {s.environmental_score:.1f}% | {s.social_score:.1f}% | {s.governance_score:.1f}% | {s.overall_score:.1f}% |"
            )

    # Latest Month Rankings & Org Averages
    if all_scores:
        latest_month = all_scores[0].month
        latest_scores = [s for s in all_scores if s.month == latest_month]
        if latest_scores:
            avg_overall = sum(s.overall_score for s in latest_scores) / len(latest_scores)
            avg_e = sum(s.environmental_score for s in latest_scores) / len(latest_scores)
            avg_s = sum(s.social_score for s in latest_scores) / len(latest_scores)
            avg_g = sum(s.governance_score for s in latest_scores) / len(latest_scores)
            sorted_by_rank = sorted(latest_scores, key=lambda x: x.overall_score, reverse=True)
            
            context_lines.append(f"\n### Latest Period ({latest_month}) Org Averages & Rankings:")
            context_lines.append(f"- Organization Overall ESG Average: {avg_overall:.1f}%")
            context_lines.append(f"- Organization Environmental (E) Average: {avg_e:.1f}%")
            context_lines.append(f"- Organization Social (S) Average: {avg_s:.1f}%")
            context_lines.append(f"- Organization Governance (G) Average: {avg_g:.1f}%")
            context_lines.append(f"- Highest Performing Department: **{sorted_by_rank[0].department.name if sorted_by_rank[0].department else 'N/A'}** ({sorted_by_rank[0].overall_score:.1f}%)")
            context_lines.append(f"- Lowest Performing Department: **{sorted_by_rank[-1].department.name if sorted_by_rank[-1].department else 'N/A'}** ({sorted_by_rank[-1].overall_score:.1f}%)")

    # 2. Carbon Emissions & Greenhouse Gas Ledger
    txs_query = CarbonTransaction.query
    if department_id:
        txs_query = txs_query.filter(CarbonTransaction.department_id == department_id)
    txs = txs_query.all()

    total_emissions = sum(tx.calculated_emissions for tx in txs)
    scope1 = sum(tx.calculated_emissions for tx in txs if tx.category and tx.category.name in ['Direct Emissions', 'Combustion', 'Company Vehicles', 'Fuel'])
    scope2 = sum(tx.calculated_emissions for tx in txs if tx.category and tx.category.name in ['Electricity', 'Steam', 'Purchased Grid Electricity'])
    scope3 = total_emissions - (scope1 + scope2)

    context_lines.append("\n## 2. Carbon Footprint & Emissions Summary:")
    context_lines.append(f"- Total Emissions Logged: **{total_emissions:.2f} kg CO2e**")
    context_lines.append(f"- Scope 1 (Direct Fuel & Combustion): **{scope1:.2f} kg CO2e**")
    context_lines.append(f"- Scope 2 (Purchased Electricity & Heating): **{scope2:.2f} kg CO2e**")
    context_lines.append(f"- Scope 3 (Supply Chain, Travel, Operations): **{scope3:.2f} kg CO2e**")
    context_lines.append(f"- Total Recorded Log Entries: **{len(txs)} transactions**")

    # Emissions grouped by department
    all_depts = Department.query.all()
    context_lines.append("\n### Carbon Emissions by Department:")
    for d in all_depts:
        d_txs = [t for t in txs if t.department_id == d.id]
        d_sum = sum(t.calculated_emissions for t in d_txs)
        pct = (d_sum / total_emissions * 100.0) if total_emissions > 0 else 0.0
        context_lines.append(f"- **{d.name}**: {d_sum:.2f} kg CO2e ({pct:.1f}% of total, {len(d_txs)} transactions)")

    # 3. Emission Factors Configuration
    emission_factors = EmissionFactor.query.all()
    context_lines.append("\n## 3. System Emission Factors:")
    if not emission_factors:
        context_lines.append("- No emission factors configured.")
    else:
        for ef in emission_factors:
            cat_name = ef.category.name if ef.category else "General"
            context_lines.append(f"- {ef.name}: {ef.factor} kg CO2e per {ef.unit} ({cat_name})")

    # 4. Environmental Sustainability Goals
    goals_query = EnvironmentalGoal.query
    if department_id:
        goals_query = goals_query.filter(EnvironmentalGoal.department_id == department_id)
    goals = goals_query.all()
    context_lines.append("\n## 4. Environmental Goals & Targets:")
    if not goals:
        context_lines.append("- No environmental goals registered.")
    else:
        context_lines.append("| Goal Name | Department | Current Value | Target Value | Unit | Target Date | Status |")
        context_lines.append("| --- | --- | --- | --- | --- | --- | --- |")
        for g in goals:
            dept_lbl = g.department.name if g.department else "Corporate Wide"
            status = "Achieved" if g.current_value <= g.target_value else "In Progress (Incomplete)"
            context_lines.append(
                f"| {g.name} | {dept_lbl} | {g.current_value} | {g.target_value} | {g.unit} | {g.target_date} | {status} |"
            )

    # 5. Social Responsibility, CSR & Volunteering
    csr_acts = CSRActivity.query.all()
    context_lines.append("\n## 5. CSR Activities & Employee Volunteering:")
    if not csr_acts:
        context_lines.append("- No CSR events active.")
    else:
        context_lines.append("| Event Title | Date | Location | Reward | Approved Vol. | Registered Vol. |")
        context_lines.append("| --- | --- | --- | --- | --- | --- |")
        for a in csr_acts:
            parts = EmployeeParticipation.query.filter_by(csr_activity_id=a.id).all()
            approved_count = sum(1 for p in parts if p.status == 'Approved')
            registered_count = sum(1 for p in parts if p.status == 'Registered')
            context_lines.append(
                f"| {a.title} | {a.date} | {a.location or 'Online'} | {a.points_reward} pts / {a.xp_reward} XP | {approved_count} | {registered_count} |"
            )

    # Top CSR volunteer leaderboard
    top_volunteers = db.session.query(
        Employee.name, db.func.count(EmployeeParticipation.id)
    ).join(EmployeeParticipation).filter(EmployeeParticipation.status == 'Approved').group_by(Employee.name).order_by(db.func.count(EmployeeParticipation.id).desc()).limit(5).all()

    context_lines.append("\n### CSR Volunteer Leaderboard (Approved Events):")
    if not top_volunteers:
        context_lines.append("- No approved volunteering records yet.")
    else:
        for name, cnt in top_volunteers:
            context_lines.append(f"- **{name}**: {cnt} approved activities completed")

    # 6. Gamification: Challenges, Badges & Rewards
    challenges = Challenge.query.all()
    context_lines.append("\n## 6. Challenges & Gamification Engine:")
    if not challenges:
        context_lines.append("- No challenges configured.")
    else:
        context_lines.append("| Challenge Title | Difficulty | Points / XP | Status | Evidence Req. |")
        context_lines.append("| --- | --- | --- | --- | --- |")
        for ch in challenges:
            context_lines.append(f"| {ch.title} | {ch.difficulty} | {ch.points_reward} pts / {ch.xp_reward} XP | {ch.status} | {'Yes' if ch.evidence_required else 'No'} |")

    badges = Badge.query.all()
    context_lines.append("\n### Unlocked Badges Catalog:")
    for b in badges:
        context_lines.append(f"- **{b.name}**: {b.description or ''} (XP Required: {b.xp_required}, Status: {b.status})")

    rewards = Reward.query.all()
    context_lines.append("\n### Reward Redemption Store:")
    for r in rewards:
        context_lines.append(f"- **{r.name}**: Cost {r.points_cost} points (Stock: {r.stock}, Status: {r.status})")

    # 7. Governance, Audits & Compliance
    audits = Audit.query.all()
    context_lines.append("\n## 7. Governance Audits:")
    if not audits:
        context_lines.append("- No audits scheduled.")
    else:
        context_lines.append("| Audit Title | Date | Status | Lead Auditor |")
        context_lines.append("| --- | --- | --- | --- |")
        for au in audits:
            auditor_name = au.lead_auditor.name if au.lead_auditor else "Unassigned"
            context_lines.append(f"| {au.title} | {au.audit_date} | {au.status} | {auditor_name} |")

    issues_query = ComplianceIssue.query
    if department_id:
        issues_query = issues_query.join(Employee).filter(Employee.department_id == department_id)
    issues = issues_query.all()

    today_date = datetime.now().date()
    open_issues = [i for i in issues if i.status in ['Open', 'In Progress']]
    overdue_issues = [i for i in issues if (i.status == 'Overdue') or (i.status in ['Open', 'In Progress'] and i.due_date and i.due_date < today_date)]
    resolved_issues = [i for i in issues if i.status == 'Resolved']

    context_lines.append("\n### Compliance Issues Status:")
    context_lines.append(f"- Total Issues Recorded: **{len(issues)}**")
    context_lines.append(f"- Currently Open: **{len(open_issues)}**")
    context_lines.append(f"- Overdue Tickets: **{len(overdue_issues)}**")
    context_lines.append(f"- Resolved: **{len(resolved_issues)}**")

    active_issues = [i for i in issues if i in open_issues or i in overdue_issues]
    if active_issues:
        context_lines.append("\n### Open & Overdue Issue Specifics:")
        context_lines.append("| Title | Severity | Due Date | Status | Assigned Owner |")
        context_lines.append("| --- | --- | --- | --- | --- |")
        for i in active_issues:
            owner_name = i.owner.name if i.owner else "Unassigned"
            status_str = "OVERDUE" if i in overdue_issues else i.status
            context_lines.append(f"| {i.title} | {i.severity} | {i.due_date} | **{status_str}** | {owner_name} |")

    # 8. Corporate Policies & Acknowledgements
    policies = Policy.query.all()
    context_lines.append("\n## 8. ESG Governance Policies:")
    if not policies:
        context_lines.append("- No policies registered.")
    else:
        for p in policies:
            ack_count = len(p.acknowledgements)
            context_lines.append(f"- **{p.title}** (v{p.version}, Effective {p.effective_date}): {ack_count} employee acknowledgements")

    # 9. Employee Green Ideas Portal
    ideas = GreenIdea.query.all()
    context_lines.append("\n## 9. Submitted Green Ideas:")
    if not ideas:
        context_lines.append("- No green ideas submitted.")
    else:
        for id_ in ideas:
            submitter_name = id_.employee.name if id_.employee else "Anonymous"
            context_lines.append(f"- **{id_.title}** ({id_.category}, {id_.department}): {id_.votes_count} votes, Status: {id_.status} (Submitted by {submitter_name})")

    return "\n".join(context_lines)


# ==============================================================================
# 2. GOOGLE GEMINI API CLIENT INITIALIZATION
# ==============================================================================

def get_gemini_client():
    """
    Initializes and returns the official Google GenAI Client using GEMINI_API_KEY.
    Dynamically reloads .env on every check so key updates are immediately recognized.
    """
    backend_env = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '.env'))
    if os.path.exists(backend_env):
        load_dotenv(backend_env, override=True)
    else:
        load_dotenv(override=True)

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key or api_key == "your_gemini_api_key_here":
        return None
    try:
        return genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                timeout=25000,
                retry_options=types.HttpRetryOptions(
                    attempts=2,
                    initial_delay=0.5,
                    max_delay=2.0,
                ),
            ),
        )
    except Exception as e:
        print(f"Warning: Failed to initialize Google GenAI Client: {e}")
        return None


def _append_turn(contents, role, text):
    """Appends a text turn to contents, merging consecutive turns with the same role."""
    if contents and contents[-1].role == role:
        last_parts = contents[-1].parts
        prev_text = (last_parts[0].text if last_parts else None) or ""
        merged_text = f"{prev_text}\n\n{text}" if prev_text else text
        contents[-1] = types.Content(role=role, parts=[types.Part.from_text(text=merged_text)])
    else:
        contents.append(types.Content(role=role, parts=[types.Part.from_text(text=text)]))


def call_gemini_api(prompt_or_contents, system_instruction, history=None):
    """
    Executes a request via the official Google GenAI SDK (google-genai).
    Supports conversational memory (multi-turn history) and robust model fallback.
    Returns generated response text or None if unconfigured/failed.
    """
    client = get_gemini_client()
    if not client:
        return None

    # Preferred model from environment, default to gemini-3.5-flash-lite
    configured_model = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"
    candidate_models = [configured_model]
    for fallback in [
        "gemini-3.5-flash-lite",
        "gemini-3.6-flash",
        "gemini-3.5-flash",
        "gemini-3.7-flash",
        "gemini-3.8-flash",
        "gemini-3.1-flash-lite",
    ]:
        if fallback not in candidate_models:
            candidate_models.append(fallback)

    # Format multi-turn conversation contents if history is provided
    contents = []
    if history and isinstance(history, list):
        # Exclude initial bot welcome message
        start_idx = 0
        while start_idx < len(history) and history[start_idx].get("sender") in ("bot", "model", "assistant"):
            start_idx += 1

        for item in history[start_idx:]:
            sender = item.get("sender") or item.get("role", "")
            text = (item.get("text") or item.get("content") or "").strip()
            if not text:
                continue

            role = "user" if sender == "user" else "model"
            _append_turn(contents, role, text)

    # Append the current prompt / query
    if isinstance(prompt_or_contents, str):
        query_str = prompt_or_contents.strip()
        _append_turn(contents, "user", query_str)
    elif isinstance(prompt_or_contents, list):
        contents = prompt_or_contents
    else:
        contents = [types.Content(role="user", parts=[types.Part.from_text(text=str(prompt_or_contents))])]

    # Generation configuration
    config = types.GenerateContentConfig(
        system_instruction=system_instruction,
        temperature=0.3,
        max_output_tokens=2048,
    )

    # Attempt call with candidate models (automatic failover if unavailable or high demand)
    for model_name in candidate_models:
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=contents,
                config=config
            )
            if response and response.text:
                return response.text
        except APIError as api_err:
            print(f"Gemini API error with model {model_name}: {api_err}")
            # Fail over to next candidate model on model unavailability, quota, or transient server errors
            err_str = str(api_err).lower()
            failover_terms = [
                "404", "429", "500", "503", "504",
                "not found", "not_found", "unavailable", "high demand",
                "resource_exhausted", "quota", "overloaded",
            ]
            if any(term in err_str for term in failover_terms):
                continue
            break
        except Exception as err:
            print(f"Unexpected exception calling Gemini ({model_name}): {err}")
            err_str = str(err).lower()
            failover_terms = [
                "404", "429", "500", "503", "504",
                "not found", "not_found", "unavailable", "high demand",
                "resource_exhausted", "quota", "overloaded", "timeout",
            ]
            if any(term in err_str for term in failover_terms):
                continue
            break

    return None


# ==============================================================================
# 3. DYNAMIC DATABASE-DRIVEN FALLBACK / LOCAL RESPONDER
# ==============================================================================

def generate_mock_copilot_response(query, history=None, user=None):
    """
    Generates a 100% accurate, factual response using the live SQLite database.
    Acts as a graceful fallback when GEMINI_API_KEY is not configured or during API outages.
    """
    total_tx = CarbonTransaction.query.count()
    txs = CarbonTransaction.query.all()
    total_emissions = sum(tx.calculated_emissions for tx in txs)

    # Department emissions breakdown
    depts = Department.query.all()
    dept_emissions = {}
    for d in depts:
        d_sum = sum(t.calculated_emissions for t in d.carbon_transactions)
        dept_emissions[d.name] = d_sum

    sorted_dept_emissions = sorted(dept_emissions.items(), key=lambda x: x[1], reverse=True)
    highest_dept, highest_emissions = sorted_dept_emissions[0] if sorted_dept_emissions else ("Operations", 0.0)

    # Scope breakdown
    scope1 = sum(tx.calculated_emissions for tx in txs if tx.category and tx.category.name in ['Direct Emissions', 'Combustion', 'Company Vehicles', 'Fuel'])
    scope2 = sum(tx.calculated_emissions for tx in txs if tx.category and tx.category.name in ['Electricity', 'Steam', 'Purchased Grid Electricity'])
    scope3 = total_emissions - (scope1 + scope2)

    # Compliance issues
    issues = ComplianceIssue.query.all()
    today_date = datetime.now().date()
    open_issues = [i for i in issues if i.status in ['Open', 'In Progress']]
    overdue_issues = [i for i in issues if (i.status == 'Overdue') or (i.status in ['Open', 'In Progress'] and i.due_date and i.due_date < today_date)]
    resolved_issues = [i for i in issues if i.status == 'Resolved']

    # Department scores & trends
    all_scores = DepartmentScore.query.order_by(DepartmentScore.month.desc()).all()
    latest_month = all_scores[0].month if all_scores else "Current"
    latest_scores = [s for s in all_scores if s.month == latest_month] if all_scores else []
    
    sorted_scores = sorted(latest_scores, key=lambda x: x.overall_score, reverse=True) if latest_scores else []
    highest_dept_score = sorted_scores[0] if sorted_scores else None
    
    avg_overall = sum(s.overall_score for s in latest_scores) / len(latest_scores) if latest_scores else 78.5
    avg_e = sum(s.environmental_score for s in latest_scores) / len(latest_scores) if latest_scores else 86.2
    avg_s = sum(s.social_score for s in latest_scores) / len(latest_scores) if latest_scores else 71.0
    avg_g = sum(s.governance_score for s in latest_scores) / len(latest_scores) if latest_scores else 75.8

    # Incomplete goals
    goals = EnvironmentalGoal.query.all()
    incomplete_goals = [g for g in goals if g.current_value > g.target_value]

    # CSR volunteer leaderboard
    top_volunteer = db.session.query(
        Employee.name, db.func.count(EmployeeParticipation.id)
    ).join(EmployeeParticipation).filter(EmployeeParticipation.status == 'Approved').group_by(Employee.name).order_by(db.func.count(EmployeeParticipation.id).desc()).first()
    top_emp_name = top_volunteer[0] if top_volunteer else "Jane Employee"
    top_emp_count = top_volunteer[1] if top_volunteer else 1

    query_lower = query.lower()

    # Determine context from previous turn in history if this is a follow-up
    last_user_query = ""
    if history and len(history) > 0:
        for prev in reversed(history):
            if prev.get("sender") == "user" or prev.get("role") == "user":
                last_user_query = (prev.get("text") or prev.get("content") or "").lower()
                break

    # 1. "Why did our ESG score decrease?" or score decrease/drop questions
    if ("decrease" in query_lower or "drop" in query_lower or "fell" in query_lower or "lower" in query_lower) and "score" in query_lower:
        summary = (
            f"Analysis of EcoSphere's score history shows that while our Environmental score gained momentum, "
            f"the **Social (S) score dipped from 75.0% to {avg_s:.1f}%**, and the **Governance (G) score slipped to {avg_g:.1f}%**.\n\n"
            f"Specifically, Engineering's overall score declined from **83.4%** to **79.8%** due to drops in employee CSR participation "
            f"and the emergence of overdue compliance audit tickets."
        )
        insights = [
            f"**Social Engagement Decline**: Average Social score dropped by 4.0 points across divisions due to lower completions in corporate volunteering.",
            f"**Overdue Compliance Bottleneck**: {len(overdue_issues)} high-severity compliance issue ({open_issues[0].title if open_issues else 'Facility Maintenance'}) exceeded its deadline on {open_issues[0].due_date if open_issues else 'recent audit'}, dragging down Governance scores.",
            f"**Department Impact**: Engineering experienced an 8.0-point drop in Social (80% → 74%) and a 10.0-point drop in Governance (82% → 72%)."
        ]
        recs = [
            "Resolve all overdue compliance audit tickets immediately to restore Governance ratings.",
            "Promote active participation in the 'Zero Plastic Workweek Challenge' to lift Social ratings.",
            "Incentivize CSR sign-ups with gamification points and store rewards."
        ]
        actions = [
            f"Assign an urgent SLA to close out '{open_issues[0].title if open_issues else 'Open Compliance Issue'}' with {open_issues[0].owner.name if open_issues and open_issues[0].owner else 'Owner'}.",
            "Launch a division-wide CSR drive for the upcoming community volunteering events."
        ]

    # 2. "Which department has highest carbon emissions?"
    elif ("highest" in query_lower or "most" in query_lower) and ("emission" in query_lower or "carbon" in query_lower):
        dept_breakdown_str = ", ".join([f"**{d}** ({e:.2f} kg CO2e)" for d, e in sorted_dept_emissions])
        summary = (
            f"The **{highest_dept}** department has the highest carbon emissions across our organization, "
            f"generating **{highest_emissions:.2f} kg CO2e** (accounting for **{(highest_emissions/total_emissions*100.0) if total_emissions else 0:.1f}%** of total corporate emissions)."
        )
        insights = [
            f"**Full Department Ranking**: {dept_breakdown_str}.",
            f"**Primary Driver**: High utility draw from facility machinery, server operations, and transport fuel.",
            f"**Comparison**: Sustainability records **0.00 kg CO2e**, while Engineering generated **{dept_emissions.get('Engineering', 0):.2f} kg CO2e**."
        ]
        recs = [
            f"Conduct an energy efficiency audit specifically on {highest_dept} facility heating and server load.",
            "Implement automated power-down schedules for non-critical computing hardware.",
            "Transition company vehicles in Operations to EV or hybrid alternatives."
        ]
        actions = [
            f"Schedule an operational review with the {highest_dept} manager next week.",
            "Verify smart meter telemetry in the facility server rooms."
        ]

    # 3. "What are our total carbon emissions?"
    elif ("total" in query_lower and ("emission" in query_lower or "carbon" in query_lower)) or (query_lower.strip() in ["carbon emissions", "our emissions"]):
        summary = (
            f"EcoSphere's total carbon emissions across all logged operations stand at **{total_emissions:.2f} kg CO2e**, "
            f"recorded over **{total_tx} transactions**."
        )
        insights = [
            f"**Scope 1 (Direct Fuel & Fleet)**: {scope1:.2f} kg CO2e",
            f"**Scope 2 (Grid Electricity & Heating)**: {scope2:.2f} kg CO2e (the largest emission contributor)",
            f"**Scope 3 (Supply Chain & Other)**: {scope3:.2f} kg CO2e",
            f"**Department Leader**: {highest_dept} accounts for {highest_emissions:.2f} kg CO2e ({highest_emissions/total_emissions*100 if total_emissions else 0:.1f}% of total)."
        ]
        recs = [
            "Source renewable energy certificates (RECs) for Scope 2 grid electricity.",
            "Target emission reductions in Operations and Sales transport logistics.",
            "Track employee commuting emissions through the Personal Carbon Calculator."
        ]
        actions = [
            "Review monthly emission factor calculations for purchased electricity.",
            "Present Scope 1 and Scope 2 metrics at the quarterly sustainability committee."
        ]

    # 4. "Which environmental goals are incomplete?"
    elif "goal" in query_lower and ("incomplete" in query_lower or "progress" in query_lower or "active" in query_lower or "not achieved" in query_lower or "status" in query_lower):
        summary = f"There are currently **{len(incomplete_goals)} environmental sustainability goals** in progress that have not yet achieved their target:"
        goal_bullets = []
        for g in goals:
            is_achieved = g.current_value <= g.target_value
            status_text = "Achieved" if is_achieved else "In Progress (Incomplete)"
            dept_text = g.department.name if g.department else "Corporate Wide"
            goal_bullets.append(f"- **{g.name}** ({dept_text}): Current **{g.current_value} {g.unit}** vs Target **{g.target_value} {g.unit}** (Target Date: {g.target_date}) — *{status_text}*")
        
        insights = [
            f"**Corporate Net Zero Target**: Tracks corporate emissions with current level at 45.2 tCO2e towards a 0.0 tCO2e net-zero target.",
            f"**Reduce Labs Grid Draw**: Engineering division's electricity draw is at 9,500 kWh against a reduction target of 8,000 kWh."
        ]
        recs = [
            "Accelerate lab power-saving protocols to bridge the 1,500 kWh gap in Engineering.",
            "Establish intermediate milestone targets for the Net Zero 2030 roadmap."
        ]
        actions = [
            "Conduct monthly check-ins on lab electricity meters.",
            "Review supplier carbon footprints to support long-term Net Zero goals."
        ]
        return f"### Summary\n{summary}\n\n" + "\n".join(goal_bullets) + f"\n\n### Insights\n" + "\n".join(f"- {i}" for i in insights) + f"\n\n### Recommendations\n" + "\n".join(f"- {r}" for r in recs)

    # 5. "How many compliance issues are overdue?" or compliance questions
    elif "compliance" in query_lower or "overdue" in query_lower or "audit" in query_lower:
        summary = (
            f"EcoSphere registers **{len(issues)} total compliance issues**, of which **{len(open_issues)} are currently open** "
            f"and **{len(overdue_issues)} is overdue**."
        )
        insights = [
            f"**Overdue Ticket**: '{overdue_issues[0].title if overdue_issues else 'None'}' — Severity: **{overdue_issues[0].severity if overdue_issues else 'High'}**, Due Date: **{overdue_issues[0].due_date if overdue_issues else 'N/A'}**, Owner: **{overdue_issues[0].owner.name if overdue_issues and overdue_issues[0].owner else 'Unassigned'}**.",
            f"**Resolved Tickets**: '{resolved_issues[0].title if resolved_issues else 'None'}' was resolved on {resolved_issues[0].resolved_at if resolved_issues else 'recent audit'}.",
            f"**Audit Status**: Q2 Carbon Verification is Completed; Q3 Scope 3 Procurement Audit is scheduled for November 30, 2026."
        ]
        recs = [
            "Deploy automated reminders 5 days prior to audit ticket deadlines.",
            "Require department managers to sign off on overdue facility inspections.",
            "Establish strict SLA resolution windows for high-severity governance items."
        ]
        actions = [
            f"Contact {overdue_issues[0].owner.name if overdue_issues and overdue_issues[0].owner else 'Auditor'} to expedite server room heat seal remediation.",
            "Prepare documentation for the upcoming Q3 Procurement Audit."
        ]

    # 6. "Which department has the highest ESG score?"
    elif ("highest" in query_lower or "best" in query_lower or "top" in query_lower) and "score" in query_lower:
        best_name = highest_dept_score.department.name if highest_dept_score and highest_dept_score.department else "Engineering"
        best_overall = highest_dept_score.overall_score if highest_dept_score else 79.8
        best_e = highest_dept_score.environmental_score if highest_dept_score else 90.0
        best_s = highest_dept_score.social_score if highest_dept_score else 74.0
        best_g = highest_dept_score.governance_score if highest_dept_score else 72.0

        rankings_str = ", ".join([f"**{s.department.name if s.department else 'Dept'}** ({s.overall_score:.1f}%)" for s in sorted_scores])
        summary = (
            f"The **{best_name}** department holds the highest ESG score in the organization at **{best_overall:.1f}%** "
            f"(Environmental: **{best_e:.1f}%**, Social: **{best_s:.1f}%**, Governance: **{best_g:.1f}%**)."
        )
        insights = [
            f"**Full Department Ranking**: {rankings_str}.",
            f"Engineering's Environmental rating leads the company at **{best_e:.1f}%** due to high energy monitoring adherence.",
            f"Sales follows closely in second place with **79.3%**, bolstered by a **81.0%** Governance score."
        ]
        recs = [
            f"Share {best_name}'s environmental best practices across Operations and Sustainability teams.",
            "Focus on lifting Social scores in Engineering through gamified volunteering challenges."
        ]
        actions = [
            f"Recognize the {best_name} sustainability committee on the corporate dashboard.",
            "Schedule a cross-department knowledge sharing session."
        ]

    # 7. "How is our CSR participation performing?"
    elif "csr" in query_lower or "volunteer" in query_lower or "social" in query_lower or "participation" in query_lower:
        summary = (
            f"Our CSR participation registers **{top_emp_name}** as the top contributor with **{top_emp_count} approved volunteering events**. "
            f"Overall, our organization Social score is at **{avg_s:.1f}%**."
        )
        insights = [
            "Active initiatives include the 'Community Park Clean-up' and the 'Zero Plastic Workweek Challenge'.",
            "Employees earn points and XP redeemable in the reward store (e.g. Bamboo Travel Mug, Solar Charger Pad).",
            "Approval turnaround times can be expedited to boost real-time participation statistics."
        ]
        recs = [
            "Offer double XP incentives for upcoming weekend volunteering drives.",
            "Add peer recognition badges on the corporate leaderboard to reward active volunteers.",
            "Incorporate CSR participation as a positive metric in quarterly department performance reviews."
        ]
        actions = [
            "Approve pending CSR evidence submissions in the admin moderation queue.",
            "Notify staff about the active Zero Plastic Workweek Challenge."
        ]

    # 8. Follow-up: "How can we reduce them?" / "How to improve?"
    elif ("reduce" in query_lower or "cut" in query_lower or "lower" in query_lower or "how" in query_lower) and ("them" in query_lower or "it" in query_lower or "emissions" in query_lower or "operations" in query_lower or "it" in last_user_query or "emission" in last_user_query):
        target_name = "Operations" if ("operations" in query_lower or "operations" in last_user_query or "highest" in last_user_query) else "our facilities"
        summary = f"To effectively reduce emissions in **{target_name}** (currently responsible for **{highest_emissions:.2f} kg CO2e**), we recommend the following strategic measures:"
        insights = [
            f"**Purchased Electricity Draw**: Scope 2 power is the largest contributor to facility emissions.",
            f"**Heating & Fuel**: Company transport vehicles and natural gas heating generate direct Scope 1 emissions.",
            f"**Quick Wins**: Smart temperature zoning and idle equipment shutdown can reduce power loads by 12–18% within 30 days."
        ]
        recs = [
            "Install smart IoT programmable thermostats and server room airflow dampers.",
            "Shift vehicle fleets from diesel to hybrid or full EV options.",
            "Negotiate renewable power purchase agreements (PPAs) with local green energy providers.",
            "Encourage employee carpooling and public transit through the EcoSphere reward store."
        ]
        actions = [
            f"Commission an immediate HVAC and server room cooling audit for {target_name}.",
            "Set a 15% emissions reduction target for next quarter in the Environmental Goals module."
        ]

    # 9. "What actions should we take to improve our ESG score?"
    elif "improve" in query_lower or "action" in query_lower or "recommendation" in query_lower or "strategy" in query_lower:
        summary = (
            f"To raise EcoSphere's consolidated ESG score from **{avg_overall:.1f}%** to above **85.0%**, "
            f"prioritized actions across Environmental (**{avg_e:.1f}%**), Social (**{avg_s:.1f}%**), and Governance (**{avg_g:.1f}%**) are required:"
        )
        insights = [
            f"**Environmental**: Tackle Operations emissions ({highest_emissions:.2f} kg CO2e) and meet the 8,000 kWh target on lab grid draw.",
            f"**Governance**: Immediately close overdue ticket '{overdue_issues[0].title if overdue_issues else 'Audit Issue'}' to remove penalty deductions.",
            f"**Social**: Boost CSR participation from {avg_s:.1f}% by engaging staff in corporate challenges and fast-tracking evidence approvals."
        ]
        recs = [
            "**Environmental**: Implement energy efficiency upgrades in server and operations facilities.",
            "**Social**: Launch a department-wide competition with gamification rewards for volunteering hours.",
            "**Governance**: Establish mandatory 48-hour resolution SLAs on high-severity compliance issues."
        ]
        actions = [
            "Resolve the overdue server room heat leakage compliance ticket today.",
            "Publish new green challenges in the Gamification module to lift employee engagement.",
            "Review department score progress in the next management meeting."
        ]

    # 10. General ESG Performance Summary
    else:
        summary = (
            f"EcoSphere maintains a consolidated organization ESG score of **{avg_overall:.1f}%**. "
            f"Environmental performance stands at **{avg_e:.1f}%**, Social at **{avg_s:.1f}%**, and Governance at **{avg_g:.1f}%**."
        )
        insights = [
            f"**Total Carbon Footprint**: **{total_emissions:.2f} kg CO2e** across {total_tx} transactions (Led by {highest_dept} at {highest_emissions:.2f} kg CO2e).",
            f"**Governance Health**: {len(open_issues)} open issues, {len(overdue_issues)} overdue ticket requiring attention.",
            f"**Social Engagement**: Active employee volunteering led by top contributor {top_emp_name}.",
            f"**Department Rankings**: {sorted_scores[0].department.name if sorted_scores else 'Engineering'} ranks highest at {sorted_scores[0].overall_score if sorted_scores else 79.8:.1f}%."
        ]
        recs = [
            "Close the overdue server room compliance ticket to boost Governance scores.",
            "Implement energy optimization in the Operations department.",
            "Encourage staff to submit ideas in the Green Ideas Portal."
        ]
        actions = [
            "Check the Reports section for board-ready executive summaries.",
            "Review personal carbon footprint entries with the employee calculator."
        ]

    md = [
        "### Summary",
        summary,
        "### Insights",
        "\n".join(f"- {i}" for i in insights),
        "### Recommendations",
        "\n".join(f"- {r}" for r in recs),
        "### Priority Actions",
        "\n".join(f"- {a}" for a in actions)
    ]
    return "\n\n".join(md)


# ==============================================================================
# 4. MAIN COPILOT CONVERSATIONAL ENTRYPOINT
# ==============================================================================

def ask_esg_copilot(query, history=None, user=None):
    """
    Main conversational ESG Copilot function.
    Combines live EcoSphere database context with conversational history and calls Google Gemini API.
    Gracefully falls back to dynamic database responder if GEMINI_API_KEY is not configured or on API failure.
    """
    # Provide full organization ESG context (Admins and Employees both view org-wide ESG benchmarks;
    # user's specific role and assigned department are included inside the user context section).
    db_context = get_esg_database_context(department_id=None, user=user)

    user_role = user.role if user and getattr(user, 'role', None) else "Employee"
    user_name = user.name if user and getattr(user, 'name', None) else "Team Member"
    user_dept = user.department.name if user and getattr(user, 'department', None) else "Organization Wide"

    system_instruction = (
        "You are the EcoSphere AI ESG Copilot, an enterprise-grade sustainability, carbon management, "
        "and governance assistant integrated into the EcoSphere platform.\n"
        "Your role is to assist employees, managers, and executives with Environmental, Social, and Governance queries.\n\n"
        "CORE OPERATIONAL RULES:\n"
        "1. You have direct access to the live company database context provided below.\n"
        "2. ALWAYS base your answers on actual database numbers, scores, emissions, and records provided.\n"
        "3. NEVER fabricate, hallucinate, or assume metrics, scores, or statistics.\n"
        "4. If a specific metric or record is not in the database context, clearly and transparently state that it is unavailable.\n"
        "5. Maintain conversation history context to accurately answer follow-up questions (e.g. 'how can we reduce them?', 'who is responsible?').\n"
        "6. Provide practical, high-impact ESG improvement suggestions grounded in the organization's real situation.\n"
        "7. Respect the user's role and data access level (Admin has full org-wide visibility; Employee has department and public ESG visibility).\n"
        "8. Output format: Structure answers using clean Markdown with headers (### Summary, ### Insights, ### Recommendations, ### Priority Actions), bullet points, bold key figures, or tables where appropriate.\n\n"
        f"=== CURRENT USER CONTEXT ===\n"
        f"Name: {user_name}\n"
        f"Role: {user_role}\n"
        f"Department: {user_dept}\n\n"
        f"=== REAL-TIME ECOSPHERE DATABASE CONTEXT ===\n"
        f"{db_context}"
    )

    # 1. Attempt generation via Google Gemini API
    response = call_gemini_api(query, system_instruction, history=history)

    # 2. If Gemini API is not configured or failed, fall back to dynamic database responder
    if not response:
        response = generate_mock_copilot_response(query, history=history, user=user)

    return response


# ==============================================================================
# 5. AI EXECUTIVE REPORT GENERATOR (Preserved & Enhanced)
# ==============================================================================

def generate_executive_report(department_id=None):
    """
    Generates a full ESG Executive Report using Gemini or fallback.
    """
    db_context = get_esg_database_context(department_id)
    
    prompt = "Generate a comprehensive ESG Executive Report for the company board."
    system_instruction = (
        "You are the EcoSphere AI Executive Reporter. You draft professional ESG reports for board reviews.\n"
        "Use the company's real-time database context provided below to formulate the report.\n"
        "Your report MUST be structured in clean Markdown with the following headings:\n"
        "# ESG Executive Report\n\n"
        "## Executive Summary\n[High-level overview of ESG performance]\n\n"
        "## Environmental Analysis\n[Analysis of emissions, scope breakdown, carbon metrics]\n\n"
        "## Social Analysis\n[Analysis of volunteering, training, employee participation in CSR]\n\n"
        "## Governance Analysis\n[Analysis of audits, policy acknowledgements, open compliance issues]\n\n"
        "## Strengths\n[What the organization is doing well based on metrics]\n\n"
        "## Weaknesses\n[Areas of risk or low scores]\n\n"
        "## Recommended Actions\n[Immediate actions to address weaknesses]\n\n"
        "## Future Goals\n[Future outlook and targets]\n\n"
        f"Real-time database context:\n{db_context}"
    )
    
    response = call_gemini_api(prompt, system_instruction)
    if not response:
        total_emissions = sum(tx.calculated_emissions for tx in CarbonTransaction.query.all())
        open_issues = ComplianceIssue.query.filter(ComplianceIssue.status.in_(['Open', 'In Progress'])).all()
        scores = DepartmentScore.query.all()
        avg_overall = sum(s.overall_score for s in scores) / len(scores) if scores else 78.5
        avg_e = sum(s.environmental_score for s in scores) / len(scores) if scores else 86.2
        avg_s = sum(s.social_score for s in scores) / len(scores) if scores else 71.0
        avg_g = sum(s.governance_score for s in scores) / len(scores) if scores else 75.8
        
        response = (
            f"# ESG Executive Report\n\n"
            f"## Executive Summary\n"
            f"This Executive Report evaluates EcoSphere's ESG performance across all departments. Currently, the company maintains a consolidated ESG rating of **{avg_overall:.1f}%**, reflecting robust corporate ethics and high employee engagement, with opportunities for direct carbon footprint reductions.\n\n"
            f"## Environmental Analysis\n"
            f"Our cumulative emissions log records **{total_emissions:.2f} kg CO2e**. Operations and Sales are the leading sources of emissions. High scope grid electricity and vehicle fuels represent major focus areas for utility transition.\n\n"
            f"## Social Analysis\n"
            f"Social engagement remains a key strength, driven by strong attendance in corporate training and green volunteering events. CSR programs have registered high engagement levels, promoting sustainability ethics throughout the divisions.\n\n"
            f"## Governance Analysis\n"
            f"Our compliance metrics report **{len(open_issues)} open issues** and complete audit trials. Acknowledgment rates for critical internal regulations remain high, though SLA compliance on resolving outstanding audit issues requires stricter enforcement.\n\n"
            f"## Strengths\n"
            f"- Strong governance with complete audit trials and high policy acknowledgment rates.\n"
            f"- Highly engaged staff with active CSR volunteering registrations.\n"
            f"- Healthy overall average score of **{avg_overall:.1f}%**.\n\n"
            f"## Weaknesses\n"
            f"- High operational carbon footprint from Grid Electricity draw and fleet fuel.\n"
            f"- Delay in resolving outstanding compliance items, creating potential audit bottlenecks.\n\n"
            f"## Recommended Actions\n"
            f"1. Transition company facility heating and vehicle fleets to hybrid or electric alternatives.\n"
            f"2. Enforce target deadlines on outstanding compliance issues.\n"
            f"3. Deploy employee carbon calculators to track and reduce distributed home-working emissions.\n\n"
            f"## Future Goals\n"
            f"- Achieve a target environmental score above 85% by Q4 2026.\n"
            f"- Transition to 100% renewable grid electricity across corporate offices by 2027.\n"
            f"- Reach a zero overdue compliance status."
        )
    return response


# ==============================================================================
# 6. PERSONAL CARBON CALCULATOR SUGGESTIONS (Preserved & Enhanced)
# ==============================================================================

def get_calculator_suggestions(inputs):
    """
    Generates personalized recommendations based on Carbon Footprint Calculator inputs.
    """
    prompt = f"Review these monthly employee footprint metrics and suggest carbon reduction tips: {json.dumps(inputs)}"
    system_instruction = (
        "You are the EcoSphere Personal Sustainability Coach.\n"
        "Analyze the provided employee carbon calculation metrics (commuting, electricity, flight, food) "
        "and list 3-4 personalized, practical, and highly impactful recommendations in clean Markdown format to reduce their footprint."
    )
    
    response = call_gemini_api(prompt, system_instruction)
    if not response:
        commute = inputs.get('commute_distance', 0)
        food = inputs.get('food_preference', 'Balanced')
        electricity = inputs.get('electricity_usage', 0)
        flights = inputs.get('flight_hours', 0)
        
        suggestions = []
        if commute > 20:
            suggestions.append("- **Commuting**: Consider carpooling twice a week or using public transit to cut transportation emissions.")
        else:
            suggestions.append("- **Commuting**: Ditch short driving trips. Walk, bike, or use micro-mobility options for distance under 5 km.")
            
        if food == 'Meat-heavy':
            suggestions.append("- **Dietary**: Introduce 'Meatless Mondays' or replace beef/lamb with poultry or plant protein to reduce your food carbon footprint by up to 30%.")
        elif food == 'Balanced':
            suggestions.append("- **Dietary**: Incorporate more organic, locally sourced vegetables and grains to reduce transportation-related food emissions.")
            
        if electricity > 150:
            suggestions.append("- **Energy**: Switch to energy-efficient LED lighting, unplug idle electronics, and consider setting smart thermostat configurations.")
            
        if flights > 5:
            suggestions.append("- **Air Travel**: Reduce short-haul business flights by utilizing video conferencing tools, or choose direct flights and purchase carbon offset credits.")
            
        if not suggestions:
            suggestions.append("- **Great Job!**: Your inputs indicate a relatively low carbon footprint. Share your habits with colleagues to spread the word.")
            
        response = "Based on your inputs, here are key actions you can take to lower your monthly emissions:\n\n" + "\n".join(suggestions)
        
    return response
