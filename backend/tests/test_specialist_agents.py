from app.agents import AGENT_CATALOG, run_specialist_agents


def test_catalog_has_psychology_and_specialist_agents():
    ids={x["id"] for x in AGENT_CATALOG}
    assert {"market","technical","psychology","risk","strategy","regime","event","data_quality","education"}<=ids
    psychology=next(x for x in AGENT_CATALOG if x["id"]=="psychology")
    assert "biases" in psychology["role"].lower() or "psychology" in psychology["role"].lower()


def test_psychology_agent_checks_biases_without_diagnosing_user():
    result=run_specialist_agents(market={"indices":[]},technical=[],news={"items":[]},
        journal_insights={},data_status={"fresh":True,"connected":True,"provider":"test"})
    agent=next(x for x in result["agents"] if x["id"]=="psychology")
    bias_names={x["bias"] for x in agent["findings"]}
    assert {"Confirmation bias","FOMO / herding","Overconfidence and recency"}<=bias_names
    assert "diagnosis" in result["disclaimer"].lower()


def test_agent_team_flags_missing_or_stale_data_and_does_not_invent_regime():
    result=run_specialist_agents(market={},technical=[],news={"items":[]},
        journal_insights={},data_status={"fresh":False,"connected":False})
    by_id={x["id"]:x for x in result["agents"]}
    assert by_id["data_quality"]["status"]=="attention"
    assert by_id["regime"]["status"]=="insufficient_data"
    assert by_id["risk"]["status"]=="process_check"
    assert result["mode"]=="SPECIALIST_RESEARCH_ONLY"


def test_agent_team_reports_observation_counts_and_event_verification():
    result=run_specialist_agents(market={"indices":[{"symbol":"NIFTY 50"}]},
        technical=[{"symbol":"NIFTY 50","status":"ok"}],
        news={"items":[{"title":"Unverified headline"}]},journal_insights={"count":4},
        data_status={"fresh":True,"connected":True,"provider":"demo"})
    by_id={x["id"]:x for x in result["agents"]}
    assert "1 watchlist/index observations supplied." in by_id["market"]["findings"]
    assert by_id["event"]["status"]=="review_required"
    assert by_id["education"]["findings"][0]["journal_insights_available"] is True
