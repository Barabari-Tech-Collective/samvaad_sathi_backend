import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import fastapi
import httpx
import pytest

from src.api.dependencies.admin import get_current_admin_user
from src.api.dependencies.auth import get_current_user
from src.api.dependencies.repository import get_repository
from src.api.dependencies.session import get_async_session
from src.api.routes import teams_v2
from src.models.db.team import Team
from src.models.db.team_member import TeamMember
from src.models.db.user import User
from src.models.schemas.teams_v2 import (
    RoleDistribution,
    TeamCreate,
    TeamMemberResponse,
    TeamResponse,
    TeamsSummaryResponse,
    TeamSummaryItem,
)
from src.repository.crud.team_v2 import (
    TeamCRUDRepository,
    categorize_role,
)


def test_categorize_role_mapping():
    assert categorize_role("creator") == "creator"
    assert categorize_role("lead") == "creator"
    assert categorize_role("Team Lead") == "creator"
    assert categorize_role("Sr Facilitator") == "sr_facilitator"
    assert categorize_role("senior facilitator") == "sr_facilitator"
    assert categorize_role("Jr Facilitator") == "jr_facilitator"
    assert categorize_role("junior facilitator") == "jr_facilitator"
    assert categorize_role("Team Member") == "team_member"
    assert categorize_role("member") == "team_member"
    assert categorize_role("recruiter") == "team_member"
    assert categorize_role("placement staff") == "team_member"


def test_teams_summary_response_uses_standard_camel_case_without_duplicate_snake_keys():
    now = datetime.datetime.now(datetime.timezone.utc)
    summary = TeamsSummaryResponse(
        total_teams=2,
        total_active_members=5,
        role_distribution=RoleDistribution(
            creator=2,
            sr_facilitator=1,
            jr_facilitator=1,
            team_member=1,
        ),
        teams=[
            TeamSummaryItem(
                id=1,
                name="Program Team",
                lead_name="Akshay Srinivasan",
                lead_email="akshay@example.com",
                purposes=["Create interview", "Check student progress"],
                member_count=3,
                created_by_name="Uma",
                created_at=now,
            ),
            TeamSummaryItem(
                id=2,
                name="Placement Team",
                lead_name="Sindhura Ammaneni",
                lead_email="sindhura@example.com",
                purposes=["Bulk ATS"],
                member_count=2,
                created_by_name=None,
                created_at=now,
            ),
        ],
    )

    dump = summary.model_dump(by_alias=True)
    assert dump["totalTeams"] == 2
    assert "total_teams" not in dump
    assert dump["totalActiveMembers"] == 5
    assert "total_active_members" not in dump
    assert dump["roleDistribution"] == {
        "creator": 2,
        "srFacilitator": 1,
        "jrFacilitator": 1,
        "teamMember": 1,
    }

    team1, team2 = dump["teams"]
    assert team1["leadName"] == "Akshay Srinivasan"
    assert team1["leadEmail"] == "akshay@example.com"
    assert team1["memberCount"] == 3
    assert team1["createdByName"] == "Uma"
    assert "created_by_name" not in team1
    assert "member_count" not in team1
    assert team2["createdByName"] is None


def test_team_and_member_responses_emit_clean_camel_case_and_nullable_creator():
    now = datetime.datetime.now(datetime.timezone.utc)
    team_res = TeamResponse(
        id=10,
        name="Tech Team",
        description="Engineering, QA",
        status="active",
        member_count=4,
        created_at=now,
        purposes=["Create interview", "Bulk ATS"],
        created_by_name=None,
    )
    team_data = team_res.model_dump(by_alias=True)
    assert team_data["purposes"] == ["Create interview", "Bulk ATS"]
    assert team_data["createdByName"] is None
    assert team_data["memberCount"] == 4
    assert "created_by_name" not in team_data
    assert "member_count" not in team_data
    assert "created_at" not in team_data

    member_res = TeamMemberResponse(
        id=1,
        user_id=101,
        team_id=10,
        name="Priya Sharma",
        email="priya@example.com",
        access_role="sr_facilitator",
        purposes=["Check student progress"],
        colleges=["Govt College", "City Tech"],
        domain="IT",
        status="active",
        created_at=now,
        created_by_name="Uma",
    )
    member_data = member_res.model_dump(by_alias=True)
    assert member_data["accessRole"] == "sr_facilitator"
    assert member_data["createdByName"] == "Uma"
    assert "access_role" not in member_data
    assert "created_by_name" not in member_data


@pytest.mark.asyncio
async def test_teams_summary_requires_admin_user():
    app = fastapi.FastAPI()
    app.include_router(teams_v2.router)

    mock_repo = MagicMock(spec=TeamCRUDRepository)
    mock_repo.get_teams_summary = AsyncMock(
        return_value={
            "total_teams": 0,
            "total_active_members": 0,
            "role_distribution": {
                "creator": 0,
                "sr_facilitator": 0,
                "jr_facilitator": 0,
                "team_member": 0,
            },
            "teams": [],
        }
    )

    student = SimpleNamespace(
        id=99,
        email="student@example.test",
        is_admin=False,
        is_super_admin=False,
        role="student",
        _token_role="student",
    )
    admin = SimpleNamespace(
        id=1,
        email="admin@example.test",
        is_admin=True,
        is_super_admin=False,
        role="admin",
    )

    active_user = student

    async def _current_user():
        return active_user

    async def _no_session():
        yield None

    app.dependency_overrides[get_current_user] = _current_user
    app.dependency_overrides[get_async_session] = _no_session

    # Verify route dependency itself is get_current_admin_user
    summary_route = next(r for r in teams_v2.router.routes if r.path == "/v2/teams/summary")
    assert any(dep.call is get_current_admin_user for dep in summary_route.dependant.dependencies)
    repo_dep = next(d.call for d in summary_route.dependant.dependencies if d.name == "team_repo")
    app.dependency_overrides[repo_dep] = lambda: mock_repo

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        denied = await client.get("/v2/teams/summary")
        assert denied.status_code == 403

        active_user = admin
        allowed = await client.get("/v2/teams/summary")
        assert allowed.status_code == 200
        assert allowed.json()["totalTeams"] == 0


@pytest.mark.asyncio
async def test_create_team_and_get_all_teams_use_real_purposes_and_created_by():
    now = datetime.datetime.now(datetime.timezone.utc)
    session = MagicMock()
    added = []
    session.add = MagicMock(side_effect=lambda obj: added.append(obj))
    session.commit = AsyncMock()

    async def _refresh(obj):
        obj.id = 15
        obj.created_at = now

    session.refresh = AsyncMock(side_effect=_refresh)

    creator_result = MagicMock()
    creator_result.all.return_value = [(7, "Uma", "uma@example.test")]
    session.execute = AsyncMock(return_value=creator_result)

    repo = TeamCRUDRepository(session)
    created = await repo.create_team(
        TeamCreate(
            name="Placements",
            description="Handles drives, interviews, and shortlists",
            purposes=["Bulk ATS", "Graduation"],
        ),
        created_by=7,
    )

    stored_team: Team = added[0]
    assert stored_team.description == "Handles drives, interviews, and shortlists"
    assert stored_team.purposes == ["Bulk ATS", "Graduation"]
    assert stored_team.created_by == 7
    assert created["purposes"] == ["Bulk ATS", "Graduation"]
    assert created["created_by_name"] == "Uma"

    # Now verify get_all_teams does NOT split description on commas
    team_with_commas = Team(
        id=20,
        name="Ops",
        description="alpha, beta, gamma",
        purposes=["Bulk ATS"],
        status="active",
        created_by=None,
        created_at=now,
    )
    teams_res = MagicMock()
    teams_res.all.return_value = [(team_with_commas, 2)]
    mem_res = MagicMock()
    mem_res.all.return_value = []
    session.execute = AsyncMock(side_effect=[teams_res, mem_res])

    listed = await repo.get_all_teams()
    assert listed[0]["purposes"] == ["Bulk ATS"]
    assert listed[0]["created_by_name"] is None


@pytest.mark.asyncio
async def test_get_team_members_returns_canonical_role_and_real_creator():
    now = datetime.datetime.now(datetime.timezone.utc)
    member = TeamMember(
        id=1,
        team_id=10,
        user_id=55,
        access_role="creator",
        purposes=["Create interview"],
        colleges=None,
        status="active",
        created_by=7,
        created_at=now,
    )
    legacy_member = TeamMember(
        id=2,
        team_id=10,
        user_id=56,
        access_role="member",
        purposes=None,
        colleges=None,
        status="active",
        created_by=None,
        created_at=now,
    )
    u1 = User(id=55, name="Lead User", email="lead@example.test", password_hash="x")
    u2 = User(id=56, name="Member User", email="member@example.test", password_hash="x")

    rows_res = MagicMock()
    rows_res.all.return_value = [(member, u1), (legacy_member, u2)]
    creators_res = MagicMock()
    creators_res.all.return_value = [(7, "Uma", "uma@example.test")]

    session = MagicMock()
    session.execute = AsyncMock(side_effect=[rows_res, creators_res])

    repo = TeamCRUDRepository(session)
    members = await repo.get_team_members(team_id=10)

    # Consistent canonical access_role (same as add/update) and no guessed lead creator
    assert members[0]["access_role"] == "creator"
    assert members[0]["created_by_name"] == "Uma"
    assert members[1]["access_role"] == "member"
    assert members[1]["created_by_name"] is None


@pytest.mark.asyncio
async def test_repo_get_teams_summary_uses_real_purposes_and_creator():
    now = datetime.datetime.now(datetime.timezone.utc)
    team = Team(
        id=1,
        name="Program",
        description="Should not, be split, into purposes",
        purposes=["Create interview"],
        status="active",
        created_by=7,
        created_at=now,
    )
    lead_member = TeamMember(
        id=10,
        team_id=1,
        user_id=55,
        access_role="creator",
        purposes=["Check student progress"],
        status="active",
        created_at=now,
    )
    lead_user = User(id=55, name="Lead User", email="lead@example.test", password_hash="x")

    res_team_count = MagicMock()
    res_team_count.scalar.return_value = 1
    res_member_count = MagicMock()
    res_member_count.scalar.return_value = 1
    res_roles = MagicMock()
    res_roles.all.return_value = [("creator", 1)]
    res_teams = MagicMock()
    res_teams.all.return_value = [(team, 1)]
    res_members = MagicMock()
    res_members.all.return_value = [(lead_member, lead_user)]
    res_creators = MagicMock()
    res_creators.all.return_value = [(7, "Uma", "uma@example.test")]

    session = MagicMock()
    session.execute = AsyncMock(
        side_effect=[res_team_count, res_member_count, res_roles, res_teams, res_members, res_creators]
    )

    repo = TeamCRUDRepository(session)
    summary = await repo.get_teams_summary()

    assert summary["total_teams"] == 1
    assert summary["total_active_members"] == 1
    assert summary["role_distribution"]["creator"] == 1
    assert summary["teams"][0]["lead_name"] == "Lead User"
    assert summary["teams"][0]["lead_email"] == "lead@example.test"
    assert summary["teams"][0]["purposes"] == ["Create interview", "Check student progress"]
    assert summary["teams"][0]["created_by_name"] == "Uma"


def test_migration_backfills_team_purposes_from_description():
    import importlib.util
    from pathlib import Path

    mig_path = (
        Path(__file__).resolve().parents[2]
        / "src/repository/migrations/versions/2026_12_03_1400-b8c9d0e1f2a3_team_purposes_and_created_by.py"
    )
    spec = importlib.util.spec_from_file_location("team_purposes_mig", mig_path)
    mig = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mig)

    executed = []

    class FakeConn:
        def execute(self, stmt, params=None):
            executed.append((str(stmt), params))
            res = MagicMock()
            if "SELECT id, description" in str(stmt):
                res.fetchall.return_value = [(1, "Create interview, Bulk ATS, Create interview")]
            return res

    import json

    mig.backfill_team_purposes(FakeConn())
    assert len(executed) == 2
    assert executed[1][1]["id"] == 1
    assert json.loads(executed[1][1]["purposes"]) == ["Create interview", "Bulk ATS"]
