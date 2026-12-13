"""FastAPI adapter for the runnable in-memory vertical slice.

The storage boundary is deliberately small so it can be replaced by SQLAlchemy
without changing the domain and expert services.  Rules are kept as a draft
catalogue, while :class:`RulesetProvider` owns the immutable active snapshots.
"""

from datetime import date
from typing import Any
from uuid import uuid4

from .domain import FactType
from .rules import (
    CONCLUSION_TYPES,
    MEASURES,
    Rule,
    RuleValidationError,
    evaluate,
    load_rules,
    validate,
)
from .ruleset import RulesetProvider


def _rule_raw(rule: Rule) -> dict[str, Any]:
    return {
        "id": rule.id,
        "revision": rule.revision,
        "category": rule.category,
        "priority": rule.priority,
        "description": rule.description,
        "conditions": rule.conditions,
        "conclusions": [{"type": conclusion.type, **dict(conclusion.payload)} for conclusion in rule.conclusions],
    }


def _rule_json(rule: Rule, status: str = "draft") -> dict[str, Any]:
    return {**_rule_raw(rule), "status": status}


def create_app():
    try:
        from fastapi import FastAPI, HTTPException
        from pydantic import BaseModel, Field
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise RuntimeError("Install FastAPI and Pydantic to run the HTTP API") from exc

    class RuleInput(BaseModel):
        id: str = Field(pattern=r"^R\d{2,3}$")
        revision: int = Field(ge=1)
        category: str
        priority: int
        description: str
        conditions: dict[str, Any]
        conclusions: list[dict[str, Any]]

    class ConsultationInput(BaseModel):
        home_id: str
        mode: str = "analysis"
        period: dict[str, date]
        facts: dict[str, Any] = Field(default_factory=dict)
        target_kwh: float | None = None

    class ProfileInput(BaseModel):
        id: str | None = None
        name: str
        device_type: str = "other"
        capabilities: list[str] = Field(default_factory=list)

    app = FastAPI(title="Smart House SPPR", version="0.1.0")
    initial_rules = list(load_rules())
    provider = RulesetProvider(initial_rules)
    store: dict[str, Any] = {
        "homes": {},
        "profiles": {},
        "rules": {rule.id: {"rule": rule, "status": "active"} for rule in initial_rules},
        "consultations": {},
    }

    def current_rules() -> tuple[Rule, ...]:
        return tuple(item["rule"] for item in store["rules"].values() if item["status"] != "disabled")

    def find_rule(rule_id: str) -> dict[str, Any]:
        item = store["rules"].get(rule_id)
        if item is None:
            raise HTTPException(404, detail="rule not found")
        return item

    @app.get("/api/knowledge/schema")
    def knowledge_schema():
        return {
            "factTypes": [item.value for item in FactType],
            "operators": ["eq", "neq", "gt", "gte", "lt", "lte", "in"],
            "conclusionTypes": sorted(CONCLUSION_TYPES),
            "measures": sorted(MEASURES),
        }

    @app.get("/api/profiles")
    def profiles():
        return {"items": list(store["profiles"].values())}

    @app.post("/api/profiles")
    def add_profile(payload: ProfileInput):
        profile_id = payload.id or f"profile-{uuid4().hex[:8]}"
        if profile_id in store["profiles"]:
            raise HTTPException(409, detail="profile already exists")
        item = {"id": profile_id, **payload.model_dump(exclude={"id"})}
        store["profiles"][profile_id] = item
        return item

    @app.put("/api/profiles/{profile_id}")
    def update_profile(profile_id: str, payload: ProfileInput):
        if profile_id not in store["profiles"]:
            raise HTTPException(404, detail="profile not found")
        item = {"id": profile_id, **payload.model_dump(exclude={"id"})}
        store["profiles"][profile_id] = item
        return item

    @app.get("/api/rules")
    def rules():
        return {"items": [_rule_json(item["rule"], item["status"]) for item in store["rules"].values()],
                "rulesetVersion": provider.active().version}

    @app.post("/api/rules/validate")
    def validate_rules(payload: Any):
        try:
            parsed = validate(payload)
        except RuleValidationError as exc:
            raise HTTPException(422, detail=str(exc)) from exc
        return {"valid": True, "count": len(parsed), "ids": [rule.id for rule in parsed]}

    @app.post("/api/rules")
    def add_rule(rule: RuleInput):
        try:
            parsed = validate([rule.model_dump()])
        except RuleValidationError as exc:
            raise HTTPException(422, detail=str(exc)) from exc
        if parsed[0].id in store["rules"]:
            raise HTTPException(409, detail="rule already exists")
        store["rules"][parsed[0].id] = {"rule": parsed[0], "status": "draft"}
        return _rule_json(parsed[0], "draft")

    @app.put("/api/rules/{rule_id}")
    def update_rule(rule_id: str, rule: RuleInput):
        find_rule(rule_id)
        if rule.id != rule_id:
            raise HTTPException(422, detail="path rule id must match payload id")
        try:
            parsed = validate([rule.model_dump()])[0]
        except RuleValidationError as exc:
            raise HTTPException(422, detail=str(exc)) from exc
        status = store["rules"][rule_id]["status"]
        store["rules"][rule_id] = {"rule": parsed, "status": status if status != "active" else "draft"}
        return _rule_json(parsed, store["rules"][rule_id]["status"])

    @app.patch("/api/rules/{rule_id}/status")
    def update_rule_status(rule_id: str, payload: dict[str, Any]):
        item = find_rule(rule_id)
        status = payload.get("status")
        if status not in {"draft", "active", "disabled"}:
            raise HTTPException(422, detail="status must be draft, active, or disabled")
        item["status"] = status
        return _rule_json(item["rule"], status)

    @app.post("/api/rules/test")
    def test_rules(payload: dict[str, Any]):
        rule_ids = payload.get("ruleIds")
        selected = current_rules() if rule_ids is None else tuple(find_rule(rule_id)["rule"] for rule_id in rule_ids)
        return {"matches": [result.rule_id for result in evaluate(selected, payload.get("facts", {}))]}

    @app.post("/api/rulesets/publish")
    def publish():
        try:
            snapshot = provider.publish([_rule_raw(rule) for rule in current_rules()])
        except (RuleValidationError, ValueError) as exc:
            raise HTTPException(422, detail=str(exc)) from exc
        return {"version": snapshot.version, "status": "published", "count": len(snapshot.rules)}

    @app.get("/api/rulesets")
    def rulesets():
        return {"items": [{"version": snapshot.version, "count": len(snapshot.rules)} for snapshot in provider.history()]}

    @app.get("/api/homes")
    def homes():
        return {"items": list(store["homes"].values())}

    @app.post("/api/homes")
    def add_home(payload: dict[str, Any]):
        home_id = payload.get("id", f"home-{uuid4().hex[:8]}")
        if home_id in store["homes"]:
            raise HTTPException(409, detail="home already exists")
        item = {"id": home_id, "name": payload.get("name", "Мой дом"), "rooms": [], "devices": [], "preferences": {}}
        store["homes"][home_id] = item
        return item

    def get_home(home_id: str) -> dict[str, Any]:
        if home_id not in store["homes"]:
            raise HTTPException(404, detail="home not found")
        return store["homes"][home_id]

    @app.get("/api/homes/{home_id}")
    def home(home_id: str):
        return get_home(home_id)

    @app.get("/api/homes/{home_id}/rooms")
    def rooms(home_id: str):
        return get_home(home_id)["rooms"]

    @app.post("/api/homes/{home_id}/rooms")
    def add_room(home_id: str, payload: dict[str, Any]):
        item = get_home(home_id)
        room = {"id": payload.get("id", f"room-{uuid4().hex[:8]}"), "name": payload.get("name", "Комната")}
        item["rooms"].append(room)
        return room

    @app.get("/api/homes/{home_id}/devices")
    def devices(home_id: str):
        return get_home(home_id)["devices"]

    @app.post("/api/homes/{home_id}/devices")
    def add_device(home_id: str, payload: dict[str, Any]):
        item = get_home(home_id)
        device = {**payload, "id": payload.get("id", f"device-{uuid4().hex[:8]}")}
        item["devices"].append(device)
        return device

    def find_device(device_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
        for item in store["homes"].values():
            for device in item["devices"]:
                if device["id"] == device_id:
                    return item, device
        raise HTTPException(404, detail="device not found")

    @app.patch("/api/devices/{device_id}")
    def update_device(device_id: str, payload: dict[str, Any]):
        _, device = find_device(device_id)
        device.update(payload)
        device["id"] = device_id
        return device

    @app.delete("/api/devices/{device_id}")
    def delete_device(device_id: str):
        home_item, device = find_device(device_id)
        if device.get("critical") is True or device.get("critical_function") is True:
            raise HTTPException(409, detail="critical device cannot be deleted")
        home_item["devices"].remove(device)
        return {"deleted": True, "id": device_id}

    @app.get("/api/homes/{home_id}/preferences")
    def get_preferences(home_id: str):
        return get_home(home_id)["preferences"]

    @app.put("/api/homes/{home_id}/preferences")
    def preferences(home_id: str, payload: dict[str, Any]):
        get_home(home_id)["preferences"] = payload
        return payload

    @app.post("/api/consultations")
    def consultation(request: ConsultationInput):
        from .expert import run_consultation
        if request.mode not in {"analysis", "balanced", "target"}:
            raise HTTPException(422, detail="mode must be analysis, balanced, or target")
        get_home(request.home_id)
        snapshot = provider.active()
        result = run_consultation(snapshot.rules, request.facts)
        consultation_id = f"consult-{uuid4().hex}"
        response = {
            "consultationId": consultation_id,
            "rulesetVersion": snapshot.version,
            "status": result.status,
            "mode": request.mode,
            "recommendations": [
                {"id": recommendation.id, "deviceId": recommendation.device_id,
                 "measureCode": recommendation.measure.code, "savingKwh": None,
                 "estimateSource": "unknown", "ruleIds": recommendation.rule_ids,
                 "explanation": recommendation.explanation}
                for recommendation in result.recommendations
            ],
            "trace": [
                {"stepId": trace.step_id, "ruleId": trace.rule_id, "conclusion": trace.conclusion,
                 "explanation": trace.explanation, "matchedFactIds": trace.matched_fact_ids,
                 "producedFactIds": trace.produced_fact_ids}
                for trace in result.trace
            ],
        }
        store["consultations"][consultation_id] = response
        return response

    @app.get("/api/consultations")
    def consultations():
        return {"items": list(store["consultations"].values())}

    @app.get("/api/consultations/{consultation_id}")
    def get_consultation(consultation_id: str):
        if consultation_id not in store["consultations"]:
            raise HTTPException(404, detail="consultation not found")
        return store["consultations"][consultation_id]

    @app.get("/api/consultations/{consultation_id}/trace")
    def trace(consultation_id: str):
        return get_consultation(consultation_id)["trace"]

    return app


try:  # Keep package imports usable without optional web dependencies.
    app = create_app()
except RuntimeError:
    app = None

__all__ = ["app", "create_app"]
