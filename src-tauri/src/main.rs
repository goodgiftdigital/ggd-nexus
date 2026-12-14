use std::sync::Mutex;
use tauri::Manager;

struct EngineToken(String);

#[tauri::command]
fn get_engine_token(token: tauri::State<'_, EngineToken>) -> String {
    token.0.clone()
}
use tauri_plugin_shell::{process::CommandChild, ShellExt};

struct EngineChild(Mutex<Option<CommandChild>>);

impl Drop for EngineChild {
    fn drop(&mut self) {
        if let Ok(child_slot) = self.0.get_mut() {
            if let Some(child) = child_slot.take() {
                let _ = child.kill();
            }
        }
    }
}

fn main() {
    tauri::Builder::default()
        .plugin(tauri_plugin_shell::init())
        .invoke_handler(tauri::generate_handler![get_engine_token])
        .setup(|app| {
            let token = uuid::Uuid::new_v4().to_string();
            let command = app.shell().sidecar("nexus-engine")?.env("NEXUS_ENGINE_TOKEN", token.clone());
            let (_events, child) = command.spawn()?;
            app.manage(EngineToken(token));
            app.manage(EngineChild(Mutex::new(Some(child))));
            Ok(())
        })
        .run(tauri::generate_context!())
        .expect("error while running GGD Nexus");
}
