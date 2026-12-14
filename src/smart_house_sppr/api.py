"""FastAPI adapter for the runnable in-memory vertical slice.

The storage boundary is deliberately small so it can be replaced by SQLAlchemy
without changing the domain and expert services.  The trusted CLIPS knowledge
base is static; this API exposes consultations, homes, devices, and history.
"""

import json
import os
from datetime import date, datetime
from pathlib import Path
from typing import Any, cast
from uuid import uuid4

from .clips_runtime import (
    ClipsInferenceLimitError,
    ClipsUnavailableError,
    _split_clips_constructs,
)
from .domain import (
    FACT_DICTIONARY,
    UNKNOWN,
    Device,
    DeviceCapability,
    DeviceProfile,
    DeviceType,
    EnergyObservation,
    EstimateSource,
    FactType,
    Recommendation,
    SupportStatus,
)
from .energy import estimate_recommendation, optimize
from .fact_builder import FactBuilder
from .knowledge import (
    RuleValidationError,
    compile_ruleset,
    explain_rule_conditions,
    validate_rule,
    validate_ruleset,
)
from .persistence import ConsultationRepository

_RULESET_VERSION = 1
_RULES_JSON_PATH = Path(__file__).resolve().parents[2] / "data" / "initial_rules.json"



def create_app(database_path: str | None = None):
    try:
        from fastapi import FastAPI, HTTPException
        from fastapi.middleware.cors import CORSMiddleware
        from pydantic import BaseModel, Field
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise RuntimeError("Install FastAPI and Pydantic to run the HTTP API") from exc


    class ConsultationInput(BaseModel):
        home_id: str
        mode: str = "analysis"
        period: dict[str, date]
        facts: dict[str, Any] = Field(default_factory=dict)
        target_kwh: float | None = None
        observations: list[dict[str, Any]] = Field(default_factory=list)

    class ProfileInput(BaseModel):
        id: str | None = None
        name: str
        device_type: str = "other"
        capabilities: list[str] = Field(default_factory=list)

    app = FastAPI(title="Smart House SPPR", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    configured_database = database_path or os.getenv("SPPR_DATABASE")
    # Devices are always behind the SQLite repository. Without a configured
    # path this is an application-local in-memory SQLite database.
    repository = ConsultationRepository(configured_database or ":memory:")
    demo_home = {
        "id": "demo-home", "name": "Демонстрационный дом",
        "rooms": [{"id": "living-room", "name": "Гостиная"}],
        "devices": [{"id": "demo-ac", "home_id": "demo-home", "name": "Кондиционер", "type": "air_conditioner", "critical": False}],
        "preferences": {"comfort": "balanced"},
    }
    initial_ruleset = json.loads(_RULES_JSON_PATH.read_text(encoding="utf-8"))
    active_rules = tuple(validate_ruleset(initial_ruleset))
    # Runtime consultations always load the trusted data/rules.clp file.
    # JSON compilation is used for validation and regression tests only.
    active_rules_source = None
    active_rules_version = _RULESET_VERSION
    store: dict[str, Any] = {
        "homes": {demo_home["id"]: demo_home},
        "profiles": {},
        "rule_drafts": {rule["id"]: rule for rule in active_rules},
        "consultations": {item["consultationId"]: item for item in repository.all()},
    }

    @app.get("/api/knowledge/schema")
    def knowledge_schema():
        return {
            "factTypes": {
                fact_type.value: sorted(definition.fields)
                for fact_type, definition in FACT_DICTIONARY.items()
            },
            "operators": ["eq", "neq", "lt", "lte", "gt", "gte"],
            "conclusions": ["propose_measure", "reject_measure", "request_information", "report_anomaly", "select_strategy"],
        }

    @app.get("/api/rules")
    def rules():
        return {"items": list(store["rule_drafts"].values()), "version": active_rules_version}

    @app.post("/api/rules/validate")
    def validate_rules(payload: dict[str, Any]):
        try:
            rules_to_validate = ()
            if "rules" in payload:
                rules_to_validate = validate_ruleset(payload)
                source = compile_ruleset({"rules": list(rules_to_validate)})
            else:
                rule = validate_rule(payload)
                source = compile_ruleset({"rules": [rule]})
            import clips
            environment = clips.Environment()
            for construct in _split_clips_constructs(source):
                environment.build(construct)
            return {"valid": True, "ruleCount": len(rules_to_validate) if "rules" in payload else 1}
        except (RuleValidationError, ValueError, TypeError) as exc:
            raise HTTPException(422, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(422, detail=f"CLIPS compilation failed: {exc}") from exc

    @app.post("/api/rules")
    def add_rule(payload: dict[str, Any]):
        try:
            rule = validate_rule(payload)
        except RuleValidationError as exc:
            raise HTTPException(422, detail=str(exc)) from exc
        if rule["id"] in store["rule_drafts"]:
            raise HTTPException(409, detail="rule already exists")
        store["rule_drafts"][rule["id"]] = rule
        return rule

    @app.post("/api/rulesets/publish")
    def publish_ruleset():
        nonlocal active_rules, active_rules_source, active_rules_version
        try:
            draft = tuple(validate_ruleset({"rules": list(store["rule_drafts"].values())}))
            source = compile_ruleset({"rules": list(draft)})
            import clips
            environment = clips.Environment()
            for construct in _split_clips_constructs(source):
                environment.build(construct)
        except (RuleValidationError, ValueError, TypeError) as exc:
            raise HTTPException(422, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(422, detail=f"CLIPS compilation failed: {exc}") from exc
        active_rules = draft
        active_rules_source = source
        active_rules_version += 1
        return {"published": True, "version": active_rules_version, "ruleCount": len(active_rules)}

    persisted_demo_devices = repository.devices_for_home("demo-home")
    if persisted_demo_devices:
        demo_home["devices"] = persisted_demo_devices
    else:
        for demo_device in demo_home["devices"]:
            repository.save_device(demo_device)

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


    @app.get("/api/homes")
    def homes():
        return {"items": list(store["homes"].values())}

    @app.post("/api/homes")
    def add_home(payload: dict[str, Any]):
        home_id = payload.get("id", f"home-{uuid4().hex[:8]}")
        if home_id in store["homes"]:
            raise HTTPException(409, detail="home already exists")
        item = {"id": home_id, "name": payload.get("name", "Мой дом"), "rooms": [], "devices": repository.devices_for_home(home_id), "preferences": {}}
        store["homes"][home_id] = item
        return item

    @app.patch("/api/homes/{home_id}")
    def update_home(home_id: str, payload: dict[str, Any]):
        item = get_home(home_id)
        name = payload.get("name")
        if not isinstance(name, str) or not name.strip():
            raise HTTPException(422, detail="home name must be a non-empty string")
        item["name"] = name.strip()
        return item

    @app.delete("/api/homes/{home_id}")
    def delete_home(home_id: str):
        item = get_home(home_id)
        if any(device.get("critical") is True or device.get("critical_function") is True for device in item["devices"]):
            raise HTTPException(409, detail="home contains a critical device")
        repository.delete_devices_for_home(home_id)
        del store["homes"][home_id]
        return {"deleted": True, "id": home_id}

    def get_home(home_id: str) -> dict[str, Any]:
        if home_id not in store["homes"]:
            persisted_devices = repository.devices_for_home(home_id)
            if not persisted_devices:
                raise HTTPException(404, detail="home not found")
            store["homes"][home_id] = {
                "id": home_id, "name": f"Логический дом {home_id}",
                "rooms": [], "devices": persisted_devices, "preferences": {},
            }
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
        device = {**payload, "id": payload.get("id", f"device-{uuid4().hex[:8]}"), "home_id": home_id}
        item["devices"].append(device)
        repository.save_device(device)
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
        repository.save_device(device)
        return device

    @app.delete("/api/devices/{device_id}")
    def delete_device(device_id: str):
        home_item, device = find_device(device_id)
        if device.get("critical") is True or device.get("critical_function") is True:
            raise HTTPException(409, detail="critical device cannot be deleted")
        home_item["devices"].remove(device)
        repository.delete_device(device_id)
        return {"deleted": True, "id": device_id}

    @app.get("/api/homes/{home_id}/preferences")
    def get_preferences(home_id: str):
        return get_home(home_id)["preferences"]

    @app.put("/api/homes/{home_id}/preferences")
    def preferences(home_id: str, payload: dict[str, Any]):
        get_home(home_id)["preferences"] = payload
        return payload

    fact_builder = FactBuilder()

    def facts_from_home(home_item: dict[str, Any]) -> dict[str, Any]:
        return fact_builder.from_snapshot(home_item)

    @app.post("/api/consultations")
    def consultation(request: ConsultationInput):
        from .expert import run_consultation
        if request.mode not in {"analysis", "balanced", "target"}:
            raise HTTPException(422, detail="mode must be analysis, balanced, or target")
        home_item = get_home(request.home_id)
        facts = facts_from_home(home_item)
        for fact_type, values in request.facts.items():
            if not isinstance(values, dict):
                raise HTTPException(422, detail=f"fact {fact_type} must be an object")
            try:
                definition = FACT_DICTIONARY[FactType(fact_type)]
            except (KeyError, ValueError) as exc:
                raise HTTPException(422, detail=f"unsupported fact type: {fact_type}") from exc
            unknown_fields = set(values) - definition.fields
            if unknown_fields:
                raise HTTPException(
                    422,
                    detail=f"unsupported fields for {fact_type}: {sorted(unknown_fields)}",
                )
            facts.setdefault(fact_type, {}).update(values)
        try:
            result = run_consultation(facts)
        except ClipsUnavailableError as exc:
            raise HTTPException(503, detail="CLIPS runtime is unavailable") from exc
        except ClipsInferenceLimitError as exc:
            raise HTTPException(422, detail=str(exc)) from exc
        observations: list[EnergyObservation] = []
        for item in request.observations:
            try:
                source = EstimateSource(item.get("source", "measurement"))
                observations.append(EnergyObservation(
                    str(item["id"]), str(item["device_id"]),
                    datetime.fromisoformat(str(item["start"])),
                    datetime.fromisoformat(str(item["end"])),
                    item.get("consumption_kwh", UNKNOWN),
                    item.get("average_power_w", UNKNOWN),
                    item.get("mode", UNKNOWN), source,
                ))
            except (KeyError, TypeError, ValueError) as exc:
                raise HTTPException(422, detail=f"invalid energy observation: {exc}") from exc
        enriched_recommendations = []
        for recommendation in result.recommendations:
            estimate = estimate_recommendation(recommendation, observations)
            saving_kwh: Any = estimate.kwh if estimate.kwh is UNKNOWN else cast(float, estimate.kwh)
            enriched_recommendations.append(Recommendation(
                recommendation.id, recommendation.device_id, recommendation.measure,
                recommendation.status, recommendation.rule_ids, recommendation.trace_step_ids,
                saving_kwh,
                estimate.source, recommendation.explanation,
                recommendation.rejection_reason,
            ))
        result = result.__class__(tuple(enriched_recommendations), result.trace, result.status)
        synthetic_devices: dict[str, Device] = {}
        for recommendation in result.recommendations:
            code = recommendation.device_id
            if code not in synthetic_devices:
                capabilities = tuple(
                    DeviceCapability(capability, SupportStatus.SUPPORTED)
                    for capability in recommendation.measure.required_capabilities
                )
                synthetic_devices[code] = Device(
                    code, request.home_id, "room-unknown", "Consultation device",
                    DeviceProfile(f"profile-{code}", DeviceType.OTHER, "Consultation device"),
                    capabilities, available=True,
                )
        plan_result = optimize(
            result.recommendations, tuple(synthetic_devices.values()), mode=request.mode,
            baseline_kwh=request.facts.get("baseline_kwh", UNKNOWN), target_kwh=request.target_kwh if request.target_kwh is not None else UNKNOWN,
        )
        consultation_id = f"consult-{uuid4().hex}"
        matched_rule_ids = {trace.rule_id for trace in result.trace}
        rule_diagnostics = [
            {"ruleId": rule["id"], "conditions": explain_rule_conditions(rule, facts)}
            for rule in active_rules if rule["id"] not in matched_rule_ids
        ]
        response = {
            "consultationId": consultation_id,
            "rulesetVersion": _RULESET_VERSION,
            "status": result.status,
            "mode": request.mode,
            "inputSnapshot": {"homeId": request.home_id, "mode": request.mode, "period": request.period,
                              "facts": facts, "observations": request.observations, "targetKwh": request.target_kwh},
            "plan": {"recommendationIds": [item.id for item in plan_result.plan.recommendations],
                     "savingKwh": None if plan_result.plan.saving_kwh is UNKNOWN else plan_result.plan.saving_kwh,
                     "targetStatus": plan_result.plan.target_status.value, "reasons": plan_result.plan.reasons},
            "recommendations": [
                {"id": recommendation.id, "deviceId": recommendation.device_id,
                 "measureCode": recommendation.measure.code,
                 "savingKwh": None if recommendation.saving_kwh is UNKNOWN else recommendation.saving_kwh,
                 "estimateSource": recommendation.estimate_source.value,
                 "ruleIds": recommendation.rule_ids,
                 "explanation": recommendation.explanation}
                for recommendation in result.recommendations
            ],
            "ruleDiagnostics": rule_diagnostics,
            "trace": [
                {"stepId": trace.step_id, "ruleId": trace.rule_id, "conclusion": trace.conclusion,
                 "explanation": trace.explanation, "matchedFactIds": trace.matched_fact_ids,
                 "producedFactIds": trace.produced_fact_ids}
                for trace in result.trace
            ],
        }
        store["consultations"][consultation_id] = response
        if repository:
            repository.save(consultation_id, _RULESET_VERSION, response["inputSnapshot"], response)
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
