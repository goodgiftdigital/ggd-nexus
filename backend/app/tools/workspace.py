from app.tools.registry import ToolRegistry
from app.workspace import WorkspaceService


def register_workspace_tools(registry: ToolRegistry, workspace: WorkspaceService):
    registry.register(
        "workspace.list_files",
        {"type": "object", "description": "List files and folders in the local Nexus workspace.",
         "properties": {"directory": {"type": "string"}}, "required": []},
        lambda args: workspace.list_files(args.get("directory", ".")),
    )
    registry.register(
        "workspace.read_file",
        {"type": "object", "description": "Read a UTF-8 text file from the local Nexus workspace.",
         "properties": {"path": {"type": "string"}}, "required": ["path"]},
        lambda args: workspace.read_file(args["path"]),
    )
    registry.register(
        "workspace.search_files",
        {"type": "object", "description": "Search file names and UTF-8 text inside the local Nexus workspace.",
         "properties": {"query": {"type": "string"}, "directory": {"type": "string"}},
         "required": ["query"]},
        lambda args: workspace.search_files(args["query"], args.get("directory", ".")),
    )
    registry.register(
        "workspace.create_file",
        {"type": "object", "description": "Create a new file in the local Nexus workspace without overwriting existing files.",
         "properties": {"path": {"type": "string"}, "content": {"type": "string"}},
         "required": ["path", "content"]},
        lambda args: workspace.create_file(args["path"], args["content"]),
        permission="approval",
    )


    registry.register(
        "workspace.create_folder",
        {"type": "object", "description": "Create a new folder inside the local Nexus workspace.",
         "properties": {"path": {"type": "string"}}, "required": ["path"]},
        lambda args: workspace.create_folder(args["path"]),
        permission="approval",
    )
    registry.register(
        "workspace.write_file",
        {"type": "object", "description": "Edit an existing UTF-8 text file only if its current SHA-256 matches the hash returned when it was read.",
         "properties": {"path": {"type": "string"}, "content": {"type": "string"},
                        "expected_sha256": {"type": "string"}},
         "required": ["path", "content", "expected_sha256"]},
        lambda args: workspace.write_file(args["path"], args["content"], args["expected_sha256"]),
        permission="approval",
    )
    registry.register(
        "workspace.move_file",
        {"type": "object", "description": "Move an existing file inside the workspace without overwriting any destination.",
         "properties": {"source_path": {"type": "string"}, "destination_path": {"type": "string"}},
         "required": ["source_path", "destination_path"]},
        lambda args: workspace.move_file(args["source_path"], args["destination_path"]),
        permission="approval",
    )
