from uuid import uuid4
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import hmac
import os
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from .router.llm_router import ollama_status
from .chat import generate_reply, ProviderError, test_gemini_key, list_provider_models, test_provider
from .secrets import get_gemini_key, set_gemini_key, delete_gemini_key, get_provider_secret, set_provider_secret, delete_provider_secret
from .provider_config import get_all_configs, get_config, save_config, remove_config
from .storage import (init_db, save_user_message, save_assistant_message, list_conversations, get_conversation, create_agent_task, get_agent_task, list_agent_tasks, update_agent_task, append_task_event, list_task_events, recover_interrupted_agent_tasks, list_pending_task_approvals, create_task_approval, decide_task_approval, consume_task_approval, get_business_profile, save_business_profile, create_agent_schedule, list_agent_schedules, set_agent_schedule_enabled, delete_agent_schedule, list_agent_tasks_for_date)
from .workspace import WorkspaceService
from .agents.runtime import AgentTaskRuntime
from .computer_use import ComputerUseError, ComputerUseSession

app = FastAPI(title="GGD Nexus Engine", version="0.5.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://127.0.0.1:5173", "http://localhost:5173", "tauri://localhost", "http://tauri.localhost", "https://tauri.localhost"], allow_credentials=False, allow_methods=["GET", "POST", "PUT", "DELETE"], allow_headers=["Content-Type", "X-Nexus-Token"])




@app.middleware("http")
async def require_local_engine_token(request, call_next):
    expected = os.getenv("NEXUS_ENGINE_TOKEN", "").strip()
    if expected and request.url.path.startswith("/api/"):
        supplied = request.headers.get("X-Nexus-Token", "")
        if not hmac.compare_digest(supplied, expected):
            from fastapi.responses import JSONResponse
            return JSONResponse(status_code=401, content={"detail": "This Nexus engine session is not authorized."})
    return await call_next(request)

def get_workspace_service() -> WorkspaceService:
    base = Path(os.getenv("APPDATA", str(Path.home()))) / "Goodgift Digital" / "GGD Nexus" / "Workspace"
    return WorkspaceService(base)


class ChatRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=12000)
    provider: str = Field(default="auto", min_length=1, max_length=64)
    model: str | None = Field(default=None, max_length=200)
    conversation_id: str | None = Field(default=None, max_length=64)


class GeminiConfigRequest(BaseModel):
    api_key: str = Field(min_length=1, max_length=512)


class ProviderConfigRequest(BaseModel):
    type: str
    name: str = Field(min_length=1, max_length=100)
    base_url: str | None = None
    model: str | None = Field(default=None, max_length=200)
    enabled: bool = True


class ProviderSecretRequest(BaseModel):
    api_key: str = Field(min_length=1, max_length=2048)


class WorkspaceFileRequest(BaseModel):
    path: str = Field(min_length=1, max_length=500)
    content: str = Field(max_length=1_000_000)


class WorkspaceWriteFileRequest(WorkspaceFileRequest):
    expected_sha256: str = Field(min_length=64, max_length=64)


class WorkspaceFolderRequest(BaseModel):
    path: str = Field(min_length=1, max_length=500)


computer_use_session = ComputerUseSession()
agent_runtime = AgentTaskRuntime(get_workspace_service, computer_use_session)


@app.on_event("startup")
async def startup():
    init_db()
    recover_interrupted_agent_tasks()
    agent_runtime.start_scheduler()


@app.on_event("shutdown")
async def shutdown():
    await agent_runtime.shutdown()
    computer_use_session.stop()


@app.get("/health")
def health():
    return {"ok": True, "service": "ggd-nexus-engine", "version": "0.5.0"}


@app.get("/api/workspace")
def workspace_info():
    service = get_workspace_service()
    return {"root": str(service.root), "local_only": True, "max_file_bytes": service.max_file_bytes}


@app.get("/api/workspace/files")
def workspace_files(directory: str = "."):
    try:
        return get_workspace_service().list_files(directory)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/workspace/read")
def workspace_read(path: str):
    try:
        return get_workspace_service().read_file(path)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/workspace/search")
def workspace_search(q: str, directory: str = "."):
    try:
        return get_workspace_service().search_files(q, directory)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/workspace/files")
def workspace_create_file(request: WorkspaceFileRequest):
    try:
        return get_workspace_service().create_file(request.path, request.content)
    except FileExistsError as exc:
        raise HTTPException(status_code=409, detail="That file already exists. Nexus will not overwrite it.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.put("/api/workspace/files")
def workspace_write_file(request: WorkspaceWriteFileRequest):
    try:
        return get_workspace_service().write_file(request.path, request.content, request.expected_sha256)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.post("/api/workspace/folders")
def workspace_create_folder(request: WorkspaceFolderRequest):
    try:
        return get_workspace_service().create_folder(request.path)
    except FileExistsError as exc:
        raise HTTPException(status_code=409, detail="That folder already exists.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc






class BusinessProfileRequest(BaseModel):
    business_name: str = Field(default="", max_length=160)
    description: str = Field(default="", max_length=4000)
    products_services: str = Field(default="", max_length=4000)
    target_audience: str = Field(default="", max_length=2000)
    brand_voice: str = Field(default="", max_length=1000)
    goals: str = Field(default="", max_length=2000)
    channels: str = Field(default="", max_length=2000)
    working_preferences: str = Field(default="", max_length=2000)


class AgentScheduleRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=12000)
    provider: str = Field(default="auto", min_length=1, max_length=64)
    model: str | None = Field(default=None, max_length=200)
    cadence: str = Field(default="once")
    run_at: str = Field(min_length=16, max_length=32)
    timezone: str = Field(default="Africa/Lagos", max_length=80)


class ScheduleEnabledRequest(BaseModel):
    enabled: bool


@app.get("/api/business-profile")
def business_profile():
    return {"profile": get_business_profile()}


@app.put("/api/business-profile")
def update_business_profile(request: BusinessProfileRequest):
    return {"profile": save_business_profile(request.model_dump())}


@app.get("/api/agent/schedules")
def agent_schedules():
    return {"schedules": list_agent_schedules()}


@app.post("/api/agent/schedules")
def create_agent_schedule_route(request: AgentScheduleRequest):
    try:
        if request.cadence not in {"once", "daily", "weekly"}:
            raise ValueError("Choose once, daily, or weekly recurrence.")
        zone = ZoneInfo(request.timezone)
        local_run = datetime.fromisoformat(request.run_at)
        if local_run.tzinfo is not None:
            raise ValueError("Enter the scheduled date and time without a UTC offset; choose the timezone separately.")
        run_utc = local_run.replace(tzinfo=zone).astimezone(timezone.utc)
        if run_utc <= datetime.now(timezone.utc):
            raise ValueError("The scheduled time must be in the future.")
        schedule = create_agent_schedule(
            request.prompt.strip(), request.provider, request.model, request.cadence,
            request.timezone, run_utc.isoformat(timespec="seconds"),
        )
        return {"schedule": schedule}
    except (ValueError, KeyError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.put("/api/agent/schedules/{schedule_id}")
def update_agent_schedule(schedule_id: str, request: ScheduleEnabledRequest):
    try:
        return {"schedule": set_agent_schedule_enabled(schedule_id, request.enabled)}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Schedule not found.") from exc


@app.delete("/api/agent/schedules/{schedule_id}")
def remove_agent_schedule(schedule_id: str):
    if not delete_agent_schedule(schedule_id):
        raise HTTPException(status_code=404, detail="Schedule not found.")
    return {"ok": True}


@app.get("/api/agent/reports/daily")
def daily_agent_report(date: str):
    try:
        datetime.strptime(date, "%Y-%m-%d")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Date must use YYYY-MM-DD.") from exc
    tasks = list_agent_tasks_for_date(date)
    counts = {status: sum(1 for task in tasks if task["status"] == status)
              for status in ("queued", "running", "paused", "waiting_approval", "completed", "failed", "cancelled", "interrupted")}
    return {"date": date, "total": len(tasks), "counts": counts, "tasks": tasks}


class AgentTaskRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=12000)
    provider: str = Field(default="auto", min_length=1, max_length=64)
    model: str | None = Field(default=None, max_length=200)


class ApprovalDecisionRequest(BaseModel):
    approved: bool


@app.post("/api/agent/tasks")
async def create_agent_task_route(request: AgentTaskRequest):
    try:
        task = create_agent_task(request.prompt.strip(), request.provider, request.model)
        append_task_event(task["id"], "task.queued", "Task queued for the AI employee.")
        agent_runtime.start(task["id"])
        return {"task": task}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/agent/tasks")
def agent_tasks(limit: int = 50):
    return {"tasks": list_agent_tasks(limit)}


@app.get("/api/agent/tasks/{task_id}")
def agent_task_detail(task_id: str):
    task = get_agent_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found.")
    return {"task": task, "approvals": list_pending_task_approvals(task_id)}


@app.get("/api/agent/tasks/{task_id}/events")
def agent_task_events(task_id: str):
    if get_agent_task(task_id) is None:
        raise HTTPException(status_code=404, detail="Task not found.")
    return {"events": list_task_events(task_id)}



@app.post("/api/agent/tasks/{task_id}/pause")
async def pause_agent_task(task_id: str):
    try:
        await agent_runtime.pause(task_id)
        return {"ok": True, "status": "paused"}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Task not found.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.post("/api/agent/tasks/{task_id}/resume")
async def resume_agent_task(task_id: str):
    try:
        await agent_runtime.resume_task(task_id)
        return {"ok": True, "status": "running"}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Task not found.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.post("/api/agent/tasks/{task_id}/cancel")
async def cancel_agent_task(task_id: str):
    try:
        await agent_runtime.cancel(task_id)
        return {"ok": True, "status": "cancelled"}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Task not found.") from exc


@app.post("/api/agent/tasks/{task_id}/approvals/{approval_id}")
async def decide_agent_task_approval(task_id: str, approval_id: str, request: ApprovalDecisionRequest):
    if get_agent_task(task_id) is None:
        raise HTTPException(status_code=404, detail="Task not found.")
    try:
        approval = decide_task_approval(task_id, approval_id, request.approved)
        if request.approved:
            if not consume_task_approval(task_id, approval_id):
                raise ValueError("Approval could not be consumed safely.")
            await agent_runtime.resume(task_id, approval)
        else:
            update_agent_task(task_id, status="cancelled", error="The requested action was rejected.")
            append_task_event(task_id, "task.cancelled", "Task stopped because its requested action was rejected.")
        return {"ok": True, "status": approval["status"]}
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc





class ComputerActionRequest(BaseModel):
    action: dict


@app.get("/api/computer/session")
def computer_session_state():
    return computer_use_session.get_state()


@app.post("/api/computer/session/start")
def computer_session_start():
    try:
        return computer_use_session.start()
    except ComputerUseError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.post("/api/computer/session/inspect")
def computer_session_inspect():
    try:
        return computer_use_session.inspect()
    except ComputerUseError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Windows desktop inspection is unavailable in this session.") from exc


@app.post("/api/computer/session/action")
def computer_session_action(request: ComputerActionRequest):
    try:
        return computer_use_session.execute(request.action)
    except ComputerUseError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail="The desktop action could not be completed.") from exc


@app.post("/api/computer/session/pause")
def computer_session_pause():
    return computer_use_session.pause()


@app.post("/api/computer/session/resume")
def computer_session_resume():
    try:
        return computer_use_session.resume()
    except ComputerUseError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.post("/api/computer/session/stop")
def computer_session_stop():
    return computer_use_session.stop()


@app.post("/api/computer/session/takeover")
def computer_session_takeover():
    return computer_use_session.take_over()


@app.get("/api/system/ollama-status")
async def get_ollama_status():
    return await ollama_status()


@app.get("/api/config")
async def get_config_legacy():
    return {"gemini_configured": bool(get_gemini_key()) or get_provider_secret_safe("gemini"), "gemini_model": "gemini-2.5-flash", "ollama": await ollama_status()}


@app.post("/api/config/gemini")
async def configure_gemini(request: GeminiConfigRequest):
    key = request.api_key.strip()
    try:
        await test_gemini_key(key)
        set_gemini_key(key)
    except ProviderError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Windows secure credential storage is unavailable. No key was saved.") from exc
    return {"ok": True, "gemini_configured": True, "message": "Gemini connection verified and key stored securely on this device."}


@app.delete("/api/config/gemini")
def remove_gemini():
    try:
        delete_gemini_key()
        delete_provider_secret("gemini")
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Could not remove the saved Gemini credential.") from exc
    return {"ok": True, "gemini_configured": False}


@app.get("/api/providers")
def providers():
    records = get_all_configs()
    for item in records:
        item["credential_configured"] = bool(get_gemini_key()) if item["id"] == "gemini" else bool(get_provider_secret_safe(item["id"]))
        item.pop("updated_at", None)
    return {"providers": records}


def get_provider_secret_safe(provider_id: str) -> bool:
    try:
        return bool(get_provider_secret(provider_id))
    except Exception:
        return False


@app.put("/api/providers/{provider_id}")
def put_provider(provider_id: str, request: ProviderConfigRequest):
    try:
        config = save_config(provider_id, request.type, request.name, request.base_url, request.model, request.enabled)
        return {"provider": {"id": config.id, "type": config.type, "name": config.name, "enabled": config.enabled, "base_url": config.base_url, "model": config.model}}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.put("/api/providers/{provider_id}/credential")
def put_provider_credential(provider_id: str, request: ProviderSecretRequest):
    try:
        get_config(provider_id)
        set_provider_secret(provider_id, request.api_key.strip())
    except (ValueError, Exception) as exc:
        raise HTTPException(status_code=500, detail="Could not save the credential in Windows secure storage.") from exc
    return {"ok": True, "credential_configured": True}


@app.delete("/api/providers/{provider_id}")
def delete_provider(provider_id: str):
    try:
        remove_config(provider_id)
        delete_provider_secret(provider_id)
        return {"ok": True}
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Could not remove this provider configuration and credential.") from exc


@app.get("/api/providers/{provider_id}/models")
async def provider_models(provider_id: str):
    try:
        return {"models": await list_provider_models(provider_id)}
    except ProviderError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/providers/{provider_id}/test")
async def provider_test(provider_id: str):
    try:
        return await test_provider(provider_id)
    except ProviderError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/conversations")
def conversations():
    return {"conversations": list_conversations()}


@app.get("/api/conversations/{conversation_id}")
def conversation(conversation_id: str):
    result = get_conversation(conversation_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return result


@app.post("/api/chat")
async def chat(request: ChatRequest):
    prompt = request.prompt.strip()
    if not prompt:
        raise HTTPException(status_code=422, detail="Enter a message before sending.")
    conversation_id = request.conversation_id or str(uuid4())
    previous = get_conversation(conversation_id)
    history = previous["messages"][-12:] if previous else []
    context = "\n".join(f"{item['role'].upper()}: {item['content']}" for item in history)
    profile = get_business_profile()
    profile_fields = ("business_name", "description", "products_services", "target_audience", "brand_voice", "goals", "channels", "working_preferences")
    business_context = "\n".join(f"{field.replace('_', ' ').title()}: {profile[field]}" for field in profile_fields if profile.get(field))
    contextual_prompt = f"Business profile context (use only where relevant):\n{business_context}\n\n" if business_context else ""
    contextual_prompt += (f"Previous conversation:\n{context}\n\n" if context else "") + f"USER: {prompt}"
    save_user_message(conversation_id, prompt[:80], prompt, request.provider)
    try:
        reply, actual_provider, actual_model = await generate_reply(contextual_prompt, request.provider, request.model)
    except ProviderError as exc:
        return {"conversation_id": conversation_id, "provider": None, "model": None, "reply": None, "error": str(exc)}
    except Exception:
        return {"conversation_id": conversation_id, "provider": None, "model": None, "reply": None, "error": "The AI provider returned an unexpected error. Your message is saved; you can retry it."}
    save_assistant_message(conversation_id, actual_provider, reply)
    return {"conversation_id": conversation_id, "provider": actual_provider, "model": actual_model, "reply": reply}


# Ollama Model Studio endpoints. Long-running operations are tracked in-memory for this engine session.
import tempfile
import shutil
from fastapi import UploadFile, File, Form
from .models import ollama_manager


class OllamaPullRequest(BaseModel):
    model_name: str = Field(min_length=1, max_length=64)


@app.get("/api/models/ollama")
async def ollama_models():
    try:
        return {"models": await ollama_manager.list_installed_models()}
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/api/models/ollama/pull")
async def ollama_pull(request: OllamaPullRequest):
    try:
        operation_id = await ollama_manager.start_pull(request.model_name)
        return {"operation_id": operation_id}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.delete("/api/models/ollama/{model_name}")
async def ollama_delete_model(model_name: str):
    try:
        await ollama_manager.delete_model(model_name)
        return {"ok": True}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/api/models/ollama/import-gguf")
async def ollama_import_gguf(model_name: str = Form(...), file: UploadFile = File(...)):
    if not file.filename or not file.filename.lower().endswith(".gguf"):
        raise HTTPException(status_code=422, detail="Select a .gguf model file.")
    if file.size is not None and file.size > 25 * 1024 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="GGUF uploads are limited to 25 GB.")
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(prefix="nexus-gguf-", suffix=".gguf", delete=False) as temp:
            temporary = Path(temp.name)
            shutil.copyfileobj(file.file, temp)
        if temporary.stat().st_size > 25 * 1024 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="GGUF uploads are limited to 25 GB.")
        operation_id = await ollama_manager.import_gguf(temporary, model_name)
        return {"operation_id": operation_id}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=507, detail=str(exc)) from exc
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)
        await file.close()


@app.get("/api/models/operations/{operation_id}")
def get_model_operation(operation_id: str):
    result = ollama_manager.get_operation(operation_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Model operation not found. Operations do not survive an application restart.")
    return result


@app.post("/api/models/operations/{operation_id}/cancel")
async def cancel_model_operation(operation_id: str):
    if not await ollama_manager.cancel_operation(operation_id):
        raise HTTPException(status_code=404, detail="This model operation is no longer running.")
    return {"ok": True, "status": "cancelled"}
