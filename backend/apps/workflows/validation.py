"""Checks a workflow graph before it is saved, activated or run.

`check_shape` rejects anything that isn't a well-formed graph (400). `issues`
returns the problems a person can fix in the builder; a workflow can only be
turned on when none of them is an error.
"""
import re
import uuid

from jsonschema import Draft202012Validator

from apps.core.exceptions import ServiceError

from . import registry
from .registry import ACTION, CONDITION, CONTROL, TRIGGER

ID = "^[A-Za-z0-9_-]{1,40}$"
GRAPH_SCHEMA = {
    "type": "object",
    "required": ["nodes", "edges"],
    "additionalProperties": False,
    "properties": {
        "nodes": {
            "type": "array",
            "maxItems": registry.MAX_NODES,
            "items": {
                "type": "object",
                "required": ["id", "type"],
                "additionalProperties": False,
                "properties": {
                    "id": {"type": "string", "pattern": ID},
                    "type": {"type": "string", "maxLength": 40},
                    "label": {"type": "string", "maxLength": 80},
                    "position": {
                        "type": "object",
                        "required": ["x", "y"],
                        "additionalProperties": False,
                        "properties": {"x": {"type": "number"}, "y": {"type": "number"}},
                    },
                    "config": {"type": "object"},
                },
            },
        },
        "edges": {
            "type": "array",
            "maxItems": registry.MAX_EDGES,
            "items": {
                "type": "object",
                "required": ["source", "target"],
                "additionalProperties": False,
                "properties": {
                    "id": {"type": "string", "maxLength": 80},
                    "source": {"type": "string", "pattern": ID},
                    "target": {"type": "string", "pattern": ID},
                    "sourceHandle": {"type": ["string", "null"], "maxLength": 10},
                },
            },
        },
    },
}
_shape = Draft202012Validator(GRAPH_SCHEMA)
TEMPLATE = re.compile(r"\{\{\s*([^}]*?)\s*\}\}")
VAR_NAME = re.compile(r"^[a-z_][a-z0-9_]*(\.[a-z_][a-z0-9_]*)*$")


def empty_graph():
    return {"nodes": [], "edges": []}


def check_shape(graph):
    errors = sorted(_shape.iter_errors(graph), key=lambda e: list(e.path))
    if errors:
        err = errors[0]
        where = "/".join(str(p) for p in err.path) or "graph"
        raise ServiceError(f"The workflow data is malformed at {where}: {err.message}", code="invalid_graph")
    ids = [n["id"] for n in graph["nodes"]]
    if len(ids) != len(set(ids)):
        raise ServiceError("Two steps share the same id.", code="invalid_graph")
    return graph


def trigger_of(graph):
    for node in graph.get("nodes", []):
        nt = registry.get(node.get("type"))
        if nt and nt.kind == TRIGGER:
            return node
    return None


def config_with_defaults(node):
    nt = registry.get(node["type"])
    return {**registry.defaults(nt), **(node.get("config") or {})} if nt else dict(node.get("config") or {})


def successors(graph, node_id, handle=None):
    out = []
    for e in graph["edges"]:
        if e["source"] != node_id:
            continue
        if handle is not None and (e.get("sourceHandle") or "next") != handle:
            continue
        out.append(e["target"])
    return out


def _issue(level, code, message, node=None, field=None):
    item = {"level": level, "code": code, "message": message}
    if node is not None:
        item["node_id"] = node
    if field is not None:
        item["field"] = field
    return item


def _friendly(err, nt):
    path = list(err.path)
    name = path[0] if path else None
    if err.validator == "required":
        name = err.message.split("'")[1] if "'" in err.message else None
    spec = next((s for s in nt.fields if s["name"] == name), None)
    label = spec["label"] if spec else (name or "This step")
    if err.validator == "additionalProperties":
        return name, "This step has settings it doesn't use."
    if err.validator in ("required", "minLength"):
        return name, f"{label} is required."
    if err.validator == "enum":
        return name, f"Pick one of the options for {label}."
    if err.validator in ("minimum", "maximum"):
        return name, f"{label} is out of range."
    if err.validator == "maxLength":
        return name, f"{label} is too long."
    if err.validator in ("pattern", "anyOf", "format"):
        return name, f"{label} isn't valid."
    return name, f"{label}: {err.message}"


def _reachable(graph, start, *, stop=lambda node_id: False):
    seen, todo = set(), [start]
    while todo:
        current = todo.pop()
        for nxt in successors(graph, current):
            if nxt not in seen and not stop(nxt):
                seen.add(nxt)
                todo.append(nxt)
            elif stop(nxt):
                seen.add(nxt)  # the stop node itself is reached, its successors are not
    return seen


def _has_cycle(graph):
    state = {}

    def visit(node_id):
        state[node_id] = 1
        for nxt in successors(graph, node_id):
            if state.get(nxt) == 1 or (state.get(nxt) is None and visit(nxt)):
                return True
        state[node_id] = 2
        return False

    return any(state.get(n["id"]) is None and visit(n["id"]) for n in graph["nodes"])


def _check_refs(org_id, node, nt, cfg, out):
    from apps.organizations.models import OrganizationMembership
    from apps.projects.models import Project

    for spec in nt.fields:
        value = cfg.get(spec["name"])
        if not value or spec["type"] not in ("user", "project"):
            continue
        try:
            uuid.UUID(str(value))
        except ValueError:
            continue  # reported by the schema check
        if spec["type"] == "project" and not Project.objects.filter(pk=value, organization_id=org_id).exists():
            out.append(_issue("error", "missing_project", "That project no longer exists.", node["id"], spec["name"]))
        if spec["type"] == "user":
            ok = (
                OrganizationMembership.objects.filter(
                    user_id=value, organization_id=org_id, status=OrganizationMembership.Status.ACTIVE
                ).exclude(role__key="client").exists()
            )
            if not ok:
                out.append(_issue("error", "missing_member", "That person isn't on the team any more.", node["id"], spec["name"]))


def issues(graph, *, org_id=None):
    out = []
    nodes = {n["id"]: n for n in graph.get("nodes", [])}
    triggers = [n for n in nodes.values() if (registry.get(n["type"]) or registry.NodeType("", "", "", "")).kind == TRIGGER]
    if not nodes:
        return [_issue("error", "empty", "Add a trigger to start.")]
    if not triggers:
        out.append(_issue("error", "no_trigger", "Add a trigger. It decides when the workflow runs."))
    if len(triggers) > 1:
        for extra in triggers[1:]:
            out.append(_issue("error", "many_triggers", "A workflow has one trigger. Remove this one.", extra["id"]))
    trigger = triggers[0] if triggers else None
    trigger_key = trigger["type"] if trigger else None

    for node in nodes.values():
        nt = registry.get(node["type"])
        if nt is None:
            out.append(_issue("error", "unknown_type", "This kind of step doesn't exist.", node["id"]))
            continue
        if not nt.available:
            out.append(_issue("error", "unavailable", f"{nt.label}: {nt.available_note}.", node["id"]))
            continue
        cfg = config_with_defaults(node)
        for err in Draft202012Validator(registry.config_schema(nt, trigger_key)).iter_errors(cfg):
            name, message = _friendly(err, nt)
            out.append(_issue("error", "bad_config", message, node["id"], name))
        if org_id is not None:
            _check_refs(org_id, node, nt, cfg, out)
        allowed = set(registry.variables(trigger_key))
        for spec in nt.fields:
            if not spec.get("templated"):
                continue
            for name in TEMPLATE.findall(str(cfg.get(spec["name"]) or "")):
                if not VAR_NAME.match(name) or name not in allowed:
                    out.append(_issue(
                        "warning", "unknown_variable", f"{{{{{name}}}}} isn't available here and will be left empty.",
                        node["id"], spec["name"],
                    ))

    seen_edges = set()
    for e in graph.get("edges", []):
        src, dst = nodes.get(e["source"]), nodes.get(e["target"])
        if src is None or dst is None:
            out.append(_issue("error", "dangling_edge", "A connection points to a step that doesn't exist."))
            continue
        if e["source"] == e["target"]:
            out.append(_issue("error", "self_loop", "A step can't connect to itself.", e["source"]))
        src_t, dst_t = registry.get(src["type"]), registry.get(dst["type"])
        if dst_t and dst_t.kind == TRIGGER:
            out.append(_issue("error", "into_trigger", "Nothing can connect into the trigger.", dst["id"]))
        handle = e.get("sourceHandle") or "next"
        if src_t and handle not in src_t.outputs:
            out.append(_issue("error", "bad_handle", "Connect this step from its Yes or No output.", src["id"]))
        key = (e["source"], e["target"], handle)
        if key in seen_edges:
            out.append(_issue("warning", "duplicate_edge", "Two identical connections; one is enough.", src["id"]))
        seen_edges.add(key)

    if _has_cycle(graph):
        out.append(_issue("error", "cycle", "The steps loop back on themselves. Workflows must run in one direction."))
        return out
    if trigger is None:
        return out

    reachable = _reachable(graph, trigger["id"])
    if not successors(graph, trigger["id"]):
        out.append(_issue("error", "no_steps", "Connect at least one step after the trigger.", trigger["id"]))
    for node in nodes.values():
        if node["id"] != trigger["id"] and node["id"] not in reachable:
            out.append(_issue("error", "unreachable", "This step isn't connected to the trigger.", node["id"]))
        nt = registry.get(node["type"])
        if nt and nt.kind == CONDITION and node["id"] in reachable and not successors(graph, node["id"]):
            out.append(_issue("warning", "dead_end", "Nothing happens after this check. Connect Yes or No.", node["id"]))

    def is_type(kind):
        return lambda node_id: (registry.get(nodes[node_id]["type"]) or registry.NodeType("", "", "", "")).key == kind

    without_approval = _reachable(graph, trigger["id"], stop=is_type("control.approval"))
    without_analysis = _reachable(graph, trigger["id"], stop=is_type("action.analyze_request"))
    trigger_objects = set(registry.get(trigger_key).objects) if registry.get(trigger_key) else set()
    for node in nodes.values():
        nt = registry.get(node["type"])
        if nt is None or nt.kind not in (ACTION, CONTROL) or node["id"] not in reachable:
            continue
        cfg = config_with_defaults(node)
        if nt.kind == ACTION and nt.is_sensitive(cfg) and node["id"] in without_approval and nt.key != "control.approval":
            out.append(_issue(
                "error", "needs_approval", f"{nt.label} needs a 'Wait for approval' step before it.", node["id"],
            ))
        if nt.key == "action.analyze_request" and trigger_key != "client_request.created":
            out.append(_issue("error", "needs_request", "This step works only with the New client request trigger.", node["id"]))
        if nt.key == "action.create_project" and node["id"] in without_analysis:
            out.append(_issue("error", "needs_analysis", "Put 'Analyze requirements with AI' before this step.", node["id"]))
        wants_project = any(s["name"] == "project" for s in nt.fields) and not cfg.get("project")
        if wants_project and "project" not in trigger_objects and not _creates_project_before(graph, nodes, node["id"]):
            out.append(_issue("error", "needs_project", "Pick a project. This trigger doesn't come with one.", node["id"], "project"))
        if nt.key == "action.assign_task" and cfg.get("task_source") == "trigger" and "task" not in trigger_objects:
            out.append(_issue("error", "needs_task", "This trigger doesn't come with a task.", node["id"], "task_source"))
        if not cfg.get("member") and any(cfg.get(k) == "member" for k in ("assignee", "to")):
            out.append(_issue("error", "bad_config", "Pick the person.", node["id"], "member"))
    return out


def _creates_project_before(graph, nodes, node_id):
    for other in nodes.values():
        if other["type"] == "action.create_project" and node_id in _reachable(graph, other["id"]):
            return True
    return False


def errors(found):
    return [i for i in found if i["level"] == "error"]
