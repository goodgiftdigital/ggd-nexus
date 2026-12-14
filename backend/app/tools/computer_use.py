from app.tools.registry import ToolRegistry
from app.computer_use import ComputerUseSession


def register_computer_use_tools(registry: ToolRegistry, session: ComputerUseSession):
    def inspect_workspace(_args):
        snapshot = session.inspect()
        return {
            "active_window": snapshot["active_window"],
            "elements": snapshot["elements"],
            "pointer": snapshot["pointer"],
            "perception": snapshot["perception"],
        }

    registry.register(
        "computer.inspect",
        {"type": "object", "description": "Inspect the active Windows application and its accessible controls.",
         "properties": {}, "required": []},
        inspect_workspace,
    )
    definitions = [
        ("computer.click_element", "Click one uniquely named accessible control in the active window.",
         {"name": {"type": "string"}}, ["name"], "click_element"),
        ("computer.click_coordinate", "Click a coordinate inside the active application window.",
         {"x": {"type": "integer"}, "y": {"type": "integer"}}, ["x", "y"], "click_coordinate"),
        ("computer.type_text", "Type plain text into the currently focused control.",
         {"text": {"type": "string"}}, ["text"], "type_text"),
        ("computer.key_press", "Press one permitted key or key combination.",
         {"key": {"type": "string"}}, ["key"], "key_press"),
        ("computer.scroll", "Scroll the active window by a small bounded amount.",
         {"amount": {"type": "integer"}}, ["amount"], "scroll"),
        ("computer.focus_window", "Focus one uniquely matching visible application window.",
         {"title": {"type": "string"}}, ["title"], "focus_window"),
        ("computer.wait", "Wait for a short bounded period while an application updates.",
         {"seconds": {"type": "integer"}}, ["seconds"], "wait"),
    ]
    for name, description, properties, required, action_type in definitions:
        def handler(args, action_type=action_type):
            return session.execute({"type": action_type, **args})
        registry.register(
            name,
            {"type": "object", "description": description,
             "properties": properties, "required": required},
            handler,
            permission="approval",
        )
