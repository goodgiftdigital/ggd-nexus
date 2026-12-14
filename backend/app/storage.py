import os
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from uuid import uuid4
from sqlalchemy import create_engine, text

_default_data_dir = Path(os.getenv("APPDATA", str(Path.home()))) / "Goodgift Digital" / "GGD Nexus"
_default_data_dir.mkdir(parents=True, exist_ok=True)
DB_PATH = os.getenv('NEXUS_DB_PATH', str(_default_data_dir / 'nexus_tasks.db'))
Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
engine = create_engine(f'sqlite:///{DB_PATH}', connect_args={'check_same_thread': False})


def init_db():
    with engine.begin() as conn:
        conn.execute(text('''CREATE TABLE IF NOT EXISTS task_events (id INTEGER PRIMARY KEY AUTOINCREMENT, task_id TEXT NOT NULL, event_type TEXT NOT NULL, message TEXT NOT NULL, created_at DATETIME DEFAULT CURRENT_TIMESTAMP)'''))
        conn.execute(text('''CREATE TABLE IF NOT EXISTS conversations (id TEXT PRIMARY KEY, title TEXT NOT NULL, provider TEXT NOT NULL, created_at DATETIME DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME DEFAULT CURRENT_TIMESTAMP)'''))
        conn.execute(text('''CREATE TABLE IF NOT EXISTS provider_configs (id TEXT PRIMARY KEY, type TEXT NOT NULL, name TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1, base_url TEXT, model TEXT, updated_at DATETIME DEFAULT CURRENT_TIMESTAMP)'''))
        conn.execute(text('''CREATE TABLE IF NOT EXISTS conversation_messages (id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id TEXT NOT NULL, role TEXT NOT NULL, content TEXT NOT NULL, provider TEXT, created_at DATETIME DEFAULT CURRENT_TIMESTAMP, FOREIGN KEY(conversation_id) REFERENCES conversations(id) ON DELETE CASCADE)'''))
        conn.execute(text('''CREATE TABLE IF NOT EXISTS agent_tasks (
            id TEXT PRIMARY KEY, prompt TEXT NOT NULL, provider TEXT NOT NULL, model TEXT,
            status TEXT NOT NULL, result TEXT, error TEXT,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )'''))
        conn.execute(text('CREATE INDEX IF NOT EXISTS idx_agent_tasks_updated ON agent_tasks(updated_at DESC)'))
        conn.execute(text('''CREATE TABLE IF NOT EXISTS task_approvals (
            id TEXT PRIMARY KEY, task_id TEXT NOT NULL, tool_name TEXT NOT NULL,
            arguments_json TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
            expires_at DATETIME NOT NULL, created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(task_id) REFERENCES agent_tasks(id)
        )'''))
        conn.execute(text('CREATE INDEX IF NOT EXISTS idx_task_approvals_task_status ON task_approvals(task_id, status)'))
        conn.execute(text('''CREATE TABLE IF NOT EXISTS business_profile (id INTEGER PRIMARY KEY CHECK (id=1), business_name TEXT NOT NULL DEFAULT '', description TEXT NOT NULL DEFAULT '', products_services TEXT NOT NULL DEFAULT '', target_audience TEXT NOT NULL DEFAULT '', brand_voice TEXT NOT NULL DEFAULT '', goals TEXT NOT NULL DEFAULT '', channels TEXT NOT NULL DEFAULT '', working_preferences TEXT NOT NULL DEFAULT '', updated_at DATETIME DEFAULT CURRENT_TIMESTAMP)'''))
        conn.execute(text('''CREATE TABLE IF NOT EXISTS agent_schedules (id TEXT PRIMARY KEY, prompt TEXT NOT NULL, provider TEXT NOT NULL, model TEXT, cadence TEXT NOT NULL, timezone TEXT NOT NULL, next_run_at TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1, created_at DATETIME DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME DEFAULT CURRENT_TIMESTAMP)'''))
        conn.execute(text('CREATE INDEX IF NOT EXISTS idx_agent_schedules_due ON agent_schedules(enabled, next_run_at)'))


def create_agent_task(prompt: str, provider: str, model: str | None = None):
    task_id = str(uuid4())
    with engine.begin() as conn:
        conn.execute(text('''INSERT INTO agent_tasks (id, prompt, provider, model, status)
            VALUES (:id, :prompt, :provider, :model, 'queued')'''),
            {'id': task_id, 'prompt': prompt, 'provider': provider, 'model': model})
        conn.execute(text("INSERT INTO task_events (task_id, event_type, message) VALUES (:id, 'task.created', :message)"),
            {'id': task_id, 'message': 'Task accepted'})
        row = conn.execute(text('SELECT * FROM agent_tasks WHERE id=:id'), {'id': task_id}).mappings().one()
        return dict(row)


def update_agent_task(task_id: str, *, status: str | None = None, result: str | None = None, error: str | None = None):
    allowed = {'queued', 'running', 'paused', 'waiting_approval', 'completed', 'failed', 'cancelled', 'interrupted'}
    if status is not None and status not in allowed:
        raise ValueError('Unsupported task status.')
    assignments = ['updated_at=CURRENT_TIMESTAMP']
    params = {'id': task_id}
    for field, value in (('status', status), ('result', result), ('error', error)):
        if value is not None:
            assignments.append(f'{field}=:{field}')
            params[field] = value
    with engine.begin() as conn:
        result_proxy = conn.execute(text(f"UPDATE agent_tasks SET {', '.join(assignments)} WHERE id=:id"), params)
        if result_proxy.rowcount == 0:
            raise KeyError('Task not found.')
        row = conn.execute(text('SELECT * FROM agent_tasks WHERE id=:id'), {'id': task_id}).mappings().one()
        return dict(row)


def get_agent_task(task_id: str):
    with engine.begin() as conn:
        row = conn.execute(text('SELECT * FROM agent_tasks WHERE id=:id'), {'id': task_id}).mappings().first()
        return dict(row) if row else None


def list_agent_tasks(limit: int = 50):
    bounded_limit = max(1, min(int(limit), 200))
    with engine.begin() as conn:
        rows = conn.execute(text('SELECT * FROM agent_tasks ORDER BY updated_at DESC LIMIT :limit'), {'limit': bounded_limit}).mappings()
        return [dict(row) for row in rows]


def append_task_event(task_id: str, event_type: str, message: str):
    with engine.begin() as conn:
        exists = conn.execute(text('SELECT 1 FROM agent_tasks WHERE id=:id'), {'id': task_id}).first()
        if not exists:
            raise KeyError('Task not found.')
        conn.execute(text('INSERT INTO task_events (task_id, event_type, message) VALUES (:id, :type, :message)'),
            {'id': task_id, 'type': event_type[:80], 'message': message[:2000]})


def list_task_events(task_id: str):
    with engine.begin() as conn:
        rows = conn.execute(text('SELECT id, task_id, event_type, message, created_at FROM task_events WHERE task_id=:id ORDER BY id'), {'id': task_id}).mappings()
        return [dict(row) for row in rows]


def recover_interrupted_agent_tasks():
    with engine.begin() as conn:
        rows = conn.execute(text("SELECT id FROM agent_tasks WHERE status IN ('queued', 'running', 'paused', 'waiting_approval')")).mappings()
        task_ids = [row['id'] for row in rows]
        for task_id in task_ids:
            conn.execute(text("UPDATE agent_tasks SET status='interrupted', error='The application closed before this task finished.', updated_at=CURRENT_TIMESTAMP WHERE id=:id"), {'id': task_id})
            conn.execute(text("UPDATE task_approvals SET status='expired' WHERE task_id=:id AND status='pending'"), {'id': task_id})
            conn.execute(text("INSERT INTO task_events (task_id, event_type, message) VALUES (:id, 'task.interrupted', 'Task interrupted during application shutdown or restart.')"), {'id': task_id})
        return len(task_ids)


def list_pending_task_approvals(task_id: str):
    with engine.begin() as conn:
        rows = conn.execute(text("SELECT id, task_id, tool_name, arguments_json, status, expires_at, created_at FROM task_approvals WHERE task_id=:id AND status='pending' ORDER BY created_at"), {'id': task_id}).mappings()
        return [dict(row) for row in rows]


def save_user_message(conversation_id: str, title: str, prompt: str, requested_provider: str):
    """Commit the user's message before contacting an external AI provider."""
    with engine.begin() as conn:
        conn.execute(text('INSERT OR IGNORE INTO conversations (id, title, provider) VALUES (:id, :title, :provider)'), {'id': conversation_id, 'title': title[:80] or 'New conversation', 'provider': requested_provider})
        conn.execute(text("INSERT INTO conversation_messages (conversation_id, role, content, provider) VALUES (:id, 'user', :content, :provider)"), {'id': conversation_id, 'content': prompt, 'provider': requested_provider})
        conn.execute(text('UPDATE conversations SET updated_at=CURRENT_TIMESTAMP WHERE id=:id'), {'id': conversation_id})


def save_assistant_message(conversation_id: str, provider: str, reply: str):
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO conversation_messages (conversation_id, role, content, provider) VALUES (:id, 'assistant', :content, :provider)"), {'id': conversation_id, 'content': reply, 'provider': provider})
        conn.execute(text('UPDATE conversations SET provider=:provider, updated_at=CURRENT_TIMESTAMP WHERE id=:id'), {'id': conversation_id, 'provider': provider})


def save_exchange(conversation_id: str, title: str, provider: str, prompt: str, reply: str):
    save_user_message(conversation_id, title, prompt, provider)
    save_assistant_message(conversation_id, provider, reply)


def list_conversations():
    with engine.begin() as conn:
        rows = conn.execute(text('SELECT id, title, provider, created_at, updated_at FROM conversations ORDER BY updated_at DESC LIMIT 50')).mappings()
        return [dict(row) for row in rows]


def get_conversation(conversation_id: str):
    with engine.begin() as conn:
        conversation = conn.execute(text('SELECT id, title, provider, created_at, updated_at FROM conversations WHERE id=:id'), {'id': conversation_id}).mappings().first()
        if not conversation:
            return None
        messages = conn.execute(text('SELECT role, content, provider, created_at FROM conversation_messages WHERE conversation_id=:id ORDER BY id'), {'id': conversation_id}).mappings()
        return {'conversation': dict(conversation), 'messages': [dict(row) for row in messages]}


def list_provider_configs():
    with engine.begin() as conn:
        rows = conn.execute(text('SELECT id, type, name, enabled, base_url, model, updated_at FROM provider_configs ORDER BY name')).mappings()
        return [dict(row) for row in rows]


def get_provider_config(provider_id: str):
    with engine.begin() as conn:
        row = conn.execute(text('SELECT id, type, name, enabled, base_url, model, updated_at FROM provider_configs WHERE id=:id'), {'id': provider_id}).mappings().first()
        return dict(row) if row else None


def save_provider_config(config: dict):
    with engine.begin() as conn:
        conn.execute(text('''INSERT INTO provider_configs (id, type, name, enabled, base_url, model)
            VALUES (:id, :type, :name, :enabled, :base_url, :model)
            ON CONFLICT(id) DO UPDATE SET type=excluded.type, name=excluded.name, enabled=excluded.enabled,
            base_url=excluded.base_url, model=excluded.model, updated_at=CURRENT_TIMESTAMP'''), config)


def delete_provider_config(provider_id: str):
    with engine.begin() as conn:
        conn.execute(text('DELETE FROM provider_configs WHERE id=:id'), {'id': provider_id})


def create_task_approval(task_id: str, tool_name: str, arguments_json: str, ttl_minutes: int = 10):
    approval_id = str(uuid4())
    with engine.begin() as conn:
        conn.execute(text("""INSERT INTO task_approvals
            (id, task_id, tool_name, arguments_json, status, expires_at)
            VALUES (:id, :task_id, :tool_name, :arguments_json, 'pending',
                    datetime(CURRENT_TIMESTAMP, :ttl))"""),
            {"id": approval_id, "task_id": task_id, "tool_name": tool_name,
             "arguments_json": arguments_json, "ttl": f"+{max(1, min(ttl_minutes, 60))} minutes"})
        conn.execute(text("""INSERT INTO task_events (task_id, event_type, message)
            VALUES (:id, 'approval.requested', :message)"""),
            {"id": task_id, "message": f"Approval required for {tool_name}."})
        row = conn.execute(text("SELECT * FROM task_approvals WHERE id=:id"),
                           {"id": approval_id}).mappings().one()
        return dict(row)


def decide_task_approval(task_id: str, approval_id: str, approved: bool):
    status = "approved" if approved else "rejected"
    with engine.begin() as conn:
        result = conn.execute(text("""UPDATE task_approvals SET status=:status
            WHERE id=:approval_id AND task_id=:task_id AND status='pending'
            AND expires_at > CURRENT_TIMESTAMP"""),
            {"status": status, "approval_id": approval_id, "task_id": task_id})
        if result.rowcount != 1:
            raise ValueError("This approval has expired, changed, or has already been used.")
        row = conn.execute(text("SELECT * FROM task_approvals WHERE id=:id"),
                           {"id": approval_id}).mappings().one()
        conn.execute(text("""INSERT INTO task_events (task_id, event_type, message)
            VALUES (:id, :type, :message)"""),
            {"id": task_id, "type": "approval.approved" if approved else "approval.rejected",
             "message": f"Approval {status} for {row['tool_name']}."})
        return dict(row)


def consume_task_approval(task_id: str, approval_id: str):
    with engine.begin() as conn:
        result = conn.execute(text("""UPDATE task_approvals SET status='consumed'
            WHERE id=:approval_id AND task_id=:task_id AND status='approved'
            AND expires_at > CURRENT_TIMESTAMP"""),
            {"approval_id": approval_id, "task_id": task_id})
        return result.rowcount == 1


def get_business_profile():
    with engine.begin() as conn:
        row = conn.execute(text("SELECT * FROM business_profile WHERE id=1")).mappings().first()
        if not row:
            return {"business_name": "", "description": "", "products_services": "",
                    "target_audience": "", "brand_voice": "", "goals": "",
                    "channels": "", "working_preferences": "", "updated_at": None}
        return dict(row)


def save_business_profile(profile: dict):
    fields = ("business_name", "description", "products_services", "target_audience",
              "brand_voice", "goals", "channels", "working_preferences")
    values = {key: str(profile.get(key, "") or "").strip() for key in fields}
    with engine.begin() as conn:
        conn.execute(text("""INSERT INTO business_profile
            (id, business_name, description, products_services, target_audience,
             brand_voice, goals, channels, working_preferences)
            VALUES (1, :business_name, :description, :products_services, :target_audience,
             :brand_voice, :goals, :channels, :working_preferences)
            ON CONFLICT(id) DO UPDATE SET business_name=excluded.business_name,
             description=excluded.description, products_services=excluded.products_services,
             target_audience=excluded.target_audience, brand_voice=excluded.brand_voice,
             goals=excluded.goals, channels=excluded.channels,
             working_preferences=excluded.working_preferences, updated_at=CURRENT_TIMESTAMP"""), values)
        row = conn.execute(text("SELECT * FROM business_profile WHERE id=1")).mappings().one()
        return dict(row)


def create_agent_schedule(prompt: str, provider: str, model: str | None, cadence: str,
                          timezone_name: str, next_run_at: str):
    if cadence not in {"once", "daily", "weekly"}:
        raise ValueError("Schedule cadence must be once, daily, or weekly.")
    ZoneInfo(timezone_name)
    schedule_id = str(uuid4())
    with engine.begin() as conn:
        conn.execute(text("""INSERT INTO agent_schedules
            (id, prompt, provider, model, cadence, timezone, next_run_at, enabled)
            VALUES (:id, :prompt, :provider, :model, :cadence, :timezone, :next_run_at, 1)"""),
            {"id": schedule_id, "prompt": prompt, "provider": provider, "model": model,
             "cadence": cadence, "timezone": timezone_name, "next_run_at": next_run_at})
        row = conn.execute(text("SELECT * FROM agent_schedules WHERE id=:id"), {"id": schedule_id}).mappings().one()
        return dict(row)


def list_agent_schedules():
    with engine.begin() as conn:
        rows = conn.execute(text("SELECT * FROM agent_schedules ORDER BY next_run_at")).mappings()
        return [dict(row) for row in rows]


def set_agent_schedule_enabled(schedule_id: str, enabled: bool):
    with engine.begin() as conn:
        result = conn.execute(text("""UPDATE agent_schedules SET enabled=:enabled,
            updated_at=CURRENT_TIMESTAMP WHERE id=:id"""),
            {"enabled": 1 if enabled else 0, "id": schedule_id})
        if result.rowcount != 1:
            raise KeyError("Schedule not found.")
        row = conn.execute(text("SELECT * FROM agent_schedules WHERE id=:id"), {"id": schedule_id}).mappings().one()
        return dict(row)


def delete_agent_schedule(schedule_id: str):
    with engine.begin() as conn:
        result = conn.execute(text("DELETE FROM agent_schedules WHERE id=:id"), {"id": schedule_id})
        return result.rowcount == 1


def claim_due_agent_schedules():
    now = datetime.now(timezone.utc)
    now_text = now.isoformat(timespec="seconds")
    created = []
    with engine.begin() as conn:
        due = conn.execute(text("""SELECT * FROM agent_schedules
            WHERE enabled=1 AND next_run_at <= :now ORDER BY next_run_at"""),
            {"now": now_text}).mappings().all()
        for schedule in due:
            next_run = None
            enabled = 1
            if schedule["cadence"] == "once":
                enabled = 0
                next_run = schedule["next_run_at"]
            else:
                zone = ZoneInfo(schedule["timezone"])
                local_next = datetime.fromisoformat(schedule["next_run_at"]).astimezone(zone)
                increment = timedelta(days=1 if schedule["cadence"] == "daily" else 7)
                while local_next.astimezone(timezone.utc) <= now:
                    local_next += increment
                next_run = local_next.astimezone(timezone.utc).isoformat(timespec="seconds")
            updated = conn.execute(text("""UPDATE agent_schedules SET enabled=:enabled,
                next_run_at=:next_run, updated_at=CURRENT_TIMESTAMP
                WHERE id=:id AND enabled=1 AND next_run_at=:previous"""),
                {"enabled": enabled, "next_run": next_run, "id": schedule["id"],
                 "previous": schedule["next_run_at"]})
            if updated.rowcount != 1:
                continue
            task_id = str(uuid4())
            conn.execute(text("""INSERT INTO agent_tasks (id, prompt, provider, model, status)
                VALUES (:id, :prompt, :provider, :model, 'queued')"""),
                {"id": task_id, "prompt": schedule["prompt"], "provider": schedule["provider"],
                 "model": schedule["model"]})
            conn.execute(text("""INSERT INTO task_events (task_id, event_type, message)
                VALUES (:id, 'schedule.triggered', :message)"""),
                {"id": task_id, "message": f"Started from scheduled workflow {schedule['id']}."})
            row = conn.execute(text("SELECT * FROM agent_tasks WHERE id=:id"), {"id": task_id}).mappings().one()
            created.append(dict(row))
    return created


def list_agent_tasks_for_date(date_value: str, timezone_name: str = "Africa/Lagos"):
    try:
        zone = ZoneInfo(timezone_name)
        local_start = datetime.strptime(date_value, "%Y-%m-%d").replace(tzinfo=zone)
    except (ValueError, KeyError) as exc:
        raise ValueError("Use a valid date and IANA timezone.") from exc
    local_end = local_start + timedelta(days=1)
    start_utc = local_start.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    end_utc = local_end.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with engine.begin() as conn:
        rows = conn.execute(text("""SELECT * FROM agent_tasks
            WHERE created_at >= :start AND created_at < :end
            ORDER BY created_at DESC"""), {"start": start_utc, "end": end_utc}).mappings()
        return [dict(row) for row in rows]
