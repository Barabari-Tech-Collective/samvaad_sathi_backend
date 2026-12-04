import pytest
from src.services.ai_resume.scoring.project_scorer import ProjectScorer


@pytest.fixture
def scorer():
    return ProjectScorer()


def test_no_link_provided_capped_for_tech_role(scorer):
    """
    Shifa Dewani case:
    Candidate has detailed bullet points and metrics, but 0 links.
    In a data/tech domain, the score must be capped at 60% (21.0/35.0 max)
    instead of inflating to 74.5%.
    """
    projects = [
        {
            "title": "SQLite Sales Dashboard",
            "description": "Built a SQLite-backed sales dashboard using SQL (SELECT, GROUP BY, SUM/COUNT/AVG) to calculate 4 core metrics.",
            "highlights": [
                "Investigated funnel drop-offs and channel-wise conversion rates",
                "Automated weekly reporting pipelines",
                "Reduced reporting turnaround time by 30%",
                "Delivered actionable insights to business stakeholders",
            ],
            # No links
        }
    ]
    domain_profile = {"id": "data", "label": "Data & Analytics"}
    role_keywords = ["data analyst", "sql", "python", "power bi"]

    result = scorer._score_domain_aware(
        projects,
        role_keywords=role_keywords,
        domain_profile=domain_profile,
    )

    eval_item = result["projectEvaluation"][0]
    verif = eval_item["linkVerification"]

    assert verif["status"] == "NO_LINK_PROVIDED"
    assert verif["badgeType"] == "neutral"
    assert verif["isWorking"] is False
    assert verif["evidenceScore"] == 0.5
    assert "No Public Code or Demo Provided" in verif["title"]
    assert "Add a public GitHub" in verif["actionableFix"]

    # Score MUST be capped at 21.0 (60% max), cannot be 74.5!
    assert eval_item["score"] <= 21.0
    # Equivalent to <= 60% of 35
    assert (eval_item["score"] / 35.0) * 100 <= 60.0


def test_verified_live_repository_scores_full_points(scorer):
    projects = [
        {
            "title": "SQLite Sales Dashboard",
            "description": "Built a SQLite-backed sales dashboard using SQL (SELECT, GROUP BY, SUM/COUNT/AVG) to calculate 4 core metrics.",
            "highlights": [
                "Investigated funnel drop-offs and channel-wise conversion rates",
                "Automated weekly reporting pipelines",
                "Reduced reporting turnaround time by 30%",
            ],
            "repository": {
                "present": True,
                "working": True,
                "url": "https://github.com/shifa/sales-dashboard",
                "status_code": 200,
            },
        }
    ]
    domain_profile = {"id": "data", "label": "Data & Analytics"}
    role_keywords = ["data analyst", "sql"]

    result = scorer._score_domain_aware(
        projects,
        role_keywords=role_keywords,
        domain_profile=domain_profile,
    )

    eval_item = result["projectEvaluation"][0]
    verif = eval_item["linkVerification"]

    assert verif["status"] == "VERIFIED_LIVE"
    assert verif["badgeType"] == "success"
    assert verif["isWorking"] is True
    assert verif["evidenceScore"] == 7.0
    # Not capped at 21.0
    assert eval_item["score"] > 21.0


def test_private_repository_edge_case(scorer):
    projects = [
        {
            "title": "Machine Learning Model",
            "description": "Trained XGBoost model with Python",
            "highlights": ["Trained model", "95% accuracy"],
            "repository": {
                "present": True,
                "working": False,
                "url": "https://github.com/shifa/private-ml-project",
                "status_code": 404,
                "is_private_or_missing_repo": True,
                "user_exists": True,
            },
        }
    ]
    domain_profile = {"id": "software_engineering", "label": "Software Engineering"}

    result = scorer._score_domain_aware(
        projects,
        role_keywords=["python"],
        domain_profile=domain_profile,
    )

    eval_item = result["projectEvaluation"][0]
    verif = eval_item["linkVerification"]

    assert verif["status"] == "PRIVATE_REPO"
    assert verif["badgeType"] == "warning"
    assert verif["isWorking"] is False
    assert verif["evidenceScore"] == 2.5
    assert "Private" in verif["title"]
    assert "Make public" in verif["actionableFix"]
    assert eval_item["score"] <= 21.0


def test_deployment_sleeping_edge_case(scorer):
    projects = [
        {
            "title": "React Ecommerce",
            "description": "Full stack ecommerce store",
            "highlights": ["Built responsive UI", "Integrated Stripe"],
            "deployment": {
                "present": True,
                "working": False,
                "url": "https://ecommerce-demo.onrender.com",
                "status_code": 503,
                "is_sleeping_or_timeout": True,
            },
        }
    ]
    domain_profile = {"id": "software_engineering", "label": "Software Engineering"}

    result = scorer._score_domain_aware(
        projects,
        role_keywords=["react"],
        domain_profile=domain_profile,
    )

    eval_item = result["projectEvaluation"][0]
    verif = eval_item["linkVerification"]

    assert verif["status"] == "DEPLOYMENT_SLEEPING"
    assert verif["badgeType"] == "warning"
    assert verif["isWorking"] is False
    assert verif["evidenceScore"] == 4.0
    assert "Sleeping" in verif["title"]
    assert "wake up" in verif["actionableFix"].lower()


def test_broken_404_edge_case(scorer):
    projects = [
        {
            "title": "Portfolio Website",
            "description": "Personal website",
            "projectUrl": "https://broken-link-domain-1234.com/doesnotexist",
            "repository": {
                "present": False,
                "working": False,
                "status_code": 404,
            },
        }
    ]
    domain_profile = {"id": "software_engineering", "label": "Software Engineering"}

    result = scorer._score_domain_aware(
        projects,
        role_keywords=["developer"],
        domain_profile=domain_profile,
    )

    eval_item = result["projectEvaluation"][0]
    verif = eval_item["linkVerification"]

    assert verif["status"] == "BROKEN_404"
    assert verif["badgeType"] == "error"
    assert verif["isWorking"] is False
    assert verif["evidenceScore"] == 1.5
    assert "404" in verif["title"]


def test_generic_root_url_edge_case(scorer):
    projects = [
        {
            "title": "Social App",
            "description": "Social networking tool",
            "projectUrl": "https://github.com",
        }
    ]
    domain_profile = {"id": "software_engineering", "label": "Software Engineering"}

    result = scorer._score_domain_aware(
        projects,
        role_keywords=["developer"],
        domain_profile=domain_profile,
    )

    eval_item = result["projectEvaluation"][0]
    verif = eval_item["linkVerification"]

    assert verif["status"] == "GENERIC_ROOT_URL"
    assert verif["badgeType"] == "warning"
    assert verif["evidenceScore"] == 1.0


def test_invalid_format_edge_case(scorer):
    projects = [
        {
            "title": "Mobile App",
            "description": "Flutter app",
            "projectUrl": "not_a_valid_url_at_all",
        }
    ]
    domain_profile = {"id": "software_engineering", "label": "Software Engineering"}

    result = scorer._score_domain_aware(
        projects,
        role_keywords=["developer"],
        domain_profile=domain_profile,
    )

    eval_item = result["projectEvaluation"][0]
    verif = eval_item["linkVerification"]

    assert verif["status"] == "INVALID_FORMAT"
    assert verif["badgeType"] == "error"
    assert verif["evidenceScore"] == 1.0


def test_explicit_link_requirements_uses_explicit_opt_in_only():
    from src.services.ai_resume.bulk.domain_profile import explicit_link_requirements

    # Substring-matching roles like Data Entry, Financial Analyst, or Data Analyst must NOT auto-require links
    for role_name, desc, skills in [
        ("Data Entry", "Enter customer records accurately", ["Excel"]),
        ("Financial Analyst", "Prepare quarterly financial forecasts", ["Financial Modeling"]),
        ("Data Analyst", "Analyze business metrics using SQL and Python", ["SQL", "Python"]),
        ("HR Specialist", "Manage recruitment and employee relations", ["Communication"]),
    ]:
        cats = explicit_link_requirements(
            role_name=role_name,
            role_description=desc,
            evaluation_intent="",
            required_skills=skills,
        )
        assert "project_evidence" not in cats

    # Explicit opt-in via require_project_links=True enables it
    forced_cats = explicit_link_requirements(
        role_name="Operations Associate",
        role_description="Logistics",
        evaluation_intent="",
        required_skills=[],
        require_project_links=True,
    )
    assert "project_evidence" in forced_cats


def test_preassigned_project_url_binds_repository_metadata(scorer):
    from src.services.ai_resume.scoring.project_mapper import ProjectLinkMapper

    mapper = ProjectLinkMapper()
    projects = [
        {
            "title": "AI Sales Performance BI Dashboard",
            "projectUrl": "https://github.com/Harshu1707/AI_Sales_Performance_BI_Dashboard",
            "description": "Developed an AI-powered Sales Performance Dashboard to analyze sales data.",
            "highlights": ["Built interactive dashboards to visualize key performance metrics."],
        }
    ]
    validated_links = {
        "links": {
            "https://github.com/Harshu1707/AI_Sales_Performance_BI_Dashboard": {
                "url": "https://github.com/Harshu1707/AI_Sales_Performance_BI_Dashboard",
                "valid": True,
                "status_code": 200,
                "category": "repository",
                "platform": "github",
            }
        }
    }

    mapped = mapper.map_links_to_projects(projects, validated_links)
    assert mapped[0].get("repository") is not None
    assert mapped[0]["repository"]["working"] is True
    assert mapped[0]["repository"]["status_code"] == 200

    domain_profile = {"id": "data_analytics", "label": "Data and Analytics", "is_tech": True}
    eval_res = scorer._score_domain_aware(mapped, role_keywords=["python", "sql"], domain_profile=domain_profile)
    verif = eval_res["projectEvaluation"][0]["linkVerification"]
    assert verif["status"] == "VERIFIED_LIVE"
    assert verif["statusCode"] == 200
    assert verif["isWorking"] is True
    assert verif["evidenceScore"] == 7.0


def test_score_projects_without_domain_profile_does_not_cap_non_tech_roles(scorer):
    projects = [
        {
            "title": "Campus Hiring Drive",
            "description": "Coordinated outreach with 50+ colleges and optimized screening by 30% using automated tracking.",
            "highlights": [
                "Managed 500+ applicants end to end",
                "Reduced turnaround time by 30%",
                "Trained 12 student coordinators",
                "Delivered weekly hiring reports",
                "Built standardized rubric templates using Python scripts",
            ],
        }
    ]
    # Non-technical role_keywords: must NOT be capped at 21.0
    result = scorer.score_projects(projects, role_keywords=["recruitment", "operations"])
    eval_item = result["projectEvaluation"][0]
    assert eval_item["linkVerification"]["status"] == "NO_LINK_PROVIDED"
    assert eval_item["linkVerification"]["evidenceScore"] == 2.5
    assert eval_item["score"] > 21.0


@pytest.mark.asyncio
async def test_github_validator_falls_back_on_403_429_and_marks_rate_limit_unverified():
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    import httpx
    from src.utilities.link_validator import SmartLinkValidator

    validator = SmartLinkValidator()

    # 1. API returns 403 rate limit -> falls back to web -> web returns 200 -> verified!
    client_fallback = SimpleNamespace(
        get=AsyncMock(
            side_effect=[
                SimpleNamespace(status_code=403, json=lambda: {}),
                SimpleNamespace(status_code=200, url="https://github.com/alice/demo"),
            ]
        )
    )
    res_ok = await validator.validate_github_url_async(client_fallback, "https://github.com/alice/demo")
    assert res_ok["valid"] is True
    assert res_ok["status_code"] == 200
    assert client_fallback.get.await_count == 2

    # 2. Both API and web return 429 -> unverified (NOT 404 / private repo)
    client_429 = SimpleNamespace(
        get=AsyncMock(
            side_effect=[
                SimpleNamespace(status_code=429, json=lambda: {}),
                SimpleNamespace(status_code=429, url="https://github.com/alice/demo"),
            ]
        )
    )
    res_429 = await validator.validate_github_url_async(client_429, "https://github.com/alice/demo")
    assert res_429["valid"] is False
    assert res_429["unverified"] is True
    assert res_429["status_code"] == 429
    assert res_429.get("is_private_or_missing_repo") is not True

    # 3. Timeout -> unverified (NOT 404)
    client_timeout = SimpleNamespace(get=AsyncMock(side_effect=httpx.ReadTimeout("timed out")))
    res_to = await validator.validate_github_url_async(client_timeout, "https://github.com/alice/demo")
    assert res_to["valid"] is False
    assert res_to["unverified"] is True
    assert res_to["status_code"] == 0

    # 4. Unverified (429) in ProjectScorer -> LINK_UNVERIFIED, not BROKEN_404 and not capped at 21.0
    ps = ProjectScorer()
    scored = ps._score_domain_aware(
        [
            {
                "title": "Distributed Cache",
                "description": "Built Redis-compatible cache in Python.",
                "highlights": [
                    "Implemented LRU eviction",
                    "Reduced p99 latency by 40%",
                    "Added async replication",
                    "Benchmarked 10k req/s",
                ],
                "repository": {
                    "present": True,
                    "working": False,
                    "unverified": True,
                    "url": "https://github.com/alice/demo",
                    "status_code": 429,
                    "platform": "github",
                },
            }
        ],
        role_keywords=["python", "backend"],
        domain_profile={"id": "software_engineering", "label": "Software Engineering"},
    )
    item = scored["projectEvaluation"][0]
    assert item["linkVerification"]["status"] == "LINK_UNVERIFIED"
    assert item["score"] > 21.0


@pytest.mark.parametrize(
    "keywords,expected",
    [
        (["JavaScript", "Node.js", "TypeScript"], True),
        (["DevOps", "Docker", "Kubernetes"], True),
        (["Data Analyst", "Power BI"], True),
        (["Machine Learning", "TensorFlow"], True),
        (["Sales Engineer"], False),
        (["Data Entry", "Excel"], False),
        (["Financial Analyst", "Accounting"], False),
    ],
)
def test_is_tech_or_data_role_handles_modern_stacks_and_sales_engineer(scorer, keywords, expected):
    assert scorer._is_tech_or_data_role(None, keywords) is expected

