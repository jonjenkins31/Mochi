use serde_json::Value;
use std::{
    io::{BufRead, BufReader, Write},
    process::{Child, Command, Stdio},
    sync::{mpsc, Arc, Mutex},
    time::{Duration, Instant},
};
use tauri::Manager;

struct Backend {
    child: Mutex<Child>,
    input: Mutex<Option<mpsc::SyncSender<String>>>,
    latest: Arc<Mutex<Value>>,
}
impl Backend {
    fn spawn(app: &tauri::App) -> Result<Self, Box<dyn std::error::Error>> {
        let packaged = app.path().resource_dir()?.join("companion");
        let is_packaged = packaged.join("avatar.toml").is_file();
        let root = if is_packaged {
            packaged
        } else {
            std::path::Path::new(env!("CARGO_MANIFEST_DIR"))
                .join("../..")
                .canonicalize()?
        };
        let data = if let Some(path) = std::env::var_os("MOCHI_DATA_DIR") {
            std::path::PathBuf::from(path)
        } else if is_packaged {
            app.path().app_data_dir()?.join("companion")
        } else {
            root.join(".mochi/companion")
        };
        std::fs::create_dir_all(&data)?;
        let mut options = std::fs::OpenOptions::new();
        options.create(true).append(true);
        #[cfg(unix)]
        {
            use std::os::unix::fs::OpenOptionsExt;
            options.mode(0o600);
        }
        let log_path = data.join("backend.log");
        // Bound retained logs across launches; do not ship conversations in diagnostics.
        if std::fs::metadata(&log_path).is_ok_and(|m| m.len() > 5_000_000) {
            std::fs::rename(&log_path, data.join("backend.previous.log"))?;
        }
        let log = options.open(log_path)?;
        let mut process = if is_packaged {
            Command::new(root.join("runtime/mochi-companion"))
        } else {
            let mut cmd = Command::new(root.join("venv/bin/python"));
            cmd.args(["-u", "-m", "interfaces.stdio_avatar"]);
            cmd
        };
        // The release never writes configuration or conversations inside the app.
        let config = data.join("avatar.toml");
        if !config.exists() {
            use std::io::Write;
            match std::fs::OpenOptions::new()
                .write(true)
                .create_new(true)
                .open(&config)
            {
                Ok(mut file) => file.write_all(&std::fs::read(root.join("avatar.toml"))?)?,
                Err(e) if e.kind() == std::io::ErrorKind::AlreadyExists => {}
                Err(e) => return Err(e.into()),
            }
        }
        process
            .env("MOCHI_HOME", &root)
            .env("MOCHI_DATA_DIR", &data);
        if is_packaged && std::env::var_os("MOCHI_CONFIG").is_none() {
            process.env("MOCHI_CONFIG", &config);
        }
        let mut child = process
            .current_dir(if is_packaged { &data } else { &root })
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::from(log))
            .spawn()?;
        let mut input = child.stdin.take().ok_or("Missing backend stdin")?;
        let output = child.stdout.take().ok_or("Missing backend stdout")?;
        let (sender, receiver) = mpsc::sync_channel::<String>(32);
        std::thread::spawn(move || {
            for raw in receiver {
                if writeln!(input, "{}", raw).is_err() {
                    break;
                }
            }
            // Dropping stdin signals parent shutdown to the companion service.
        });
        let latest = Arc::new(Mutex::new(Value::Null));
        let state = latest.clone();
        std::thread::spawn(move || {
            let mut reader = BufReader::new(output);
            let mut revision = 0_u64;
            loop {
                // Bound each record; a broken backend cannot grow an unbounded queue.
                let mut bytes = Vec::new();
                use std::io::Read;
                match reader
                    .by_ref()
                    .take(2_000_001)
                    .read_until(b'\n', &mut bytes)
                {
                    Ok(0) | Err(_) => break,
                    Ok(_) if bytes.len() > 2_000_000 => break,
                    Ok(_) => {
                        if let Ok(mut value) = serde_json::from_slice::<Value>(&bytes) {
                            if let Some(object) = value.as_object_mut() {
                                revision += 1;
                                object.insert("_revision".into(), revision.into());
                            }
                            *state.lock().unwrap() = value;
                        }
                    }
                }
            }
            let mut latest = state.lock().unwrap();
            if latest.get("backend_error").is_none() {
                *latest = serde_json::json!({"backend_error":"Companion service stopped. Close and restart Mochi; see the backend log."});
            }
        });
        Ok(Self {
            child: Mutex::new(child),
            input: Mutex::new(Some(sender)),
            latest,
        })
    }
    fn stop(&self) {
        if let Ok(mut input) = self.input.lock() {
            input.take();
        }
        if let Ok(mut child) = self.child.lock() {
            let deadline = Instant::now() + Duration::from_secs(8);
            while Instant::now() < deadline {
                if matches!(child.try_wait(), Ok(Some(_))) {
                    return;
                }
                std::thread::sleep(Duration::from_millis(50));
            }
            let _ = child.kill();
            let _ = child.wait();
        }
    }
}
fn validate(raw: &str) -> Result<(), String> {
    if raw.len() > 12000 {
        return Err("Command too large".into());
    }
    let msg: Value = serde_json::from_str(raw).map_err(|_| "Invalid JSON")?;
    let obj = msg.as_object().ok_or("Expected command object")?;
    if obj.keys().any(|k| k != "op" && k != "value") {
        return Err("Unexpected field".into());
    }
    let value = &msg["value"];
    match msg["op"].as_str() {
        Some("send" | "expression" | "model_path")
            if value.as_str().is_some_and(|s| s.chars().count() <= 8000) =>
        {
            Ok(())
        }
        Some("speak" | "listen") if value.is_boolean() => Ok(()),
        Some("approval")
            if value.as_object().is_some_and(|o| o.len() == 2)
                && value["id"].is_string()
                && value["allow"].is_boolean() =>
        {
            Ok(())
        }
        Some("ready" | "stop" | "new") => Ok(()),
        _ => Err("Invalid command or value".into()),
    }
}
#[tauri::command]
fn command(raw: String, backend: tauri::State<Backend>) -> Result<(), String> {
    validate(&raw)?;
    let input = backend.input.lock().map_err(|_| "Backend unavailable")?;
    input
        .as_ref()
        .ok_or("Backend stopped")?
        .try_send(
            serde_json::to_string(&serde_json::from_str::<Value>(&raw).map_err(|e| e.to_string())?)
                .map_err(|e| e.to_string())?,
        )
        .map_err(|_| "Backend busy or stopped; try again".into())
}
fn changed_snapshot(value: &Value, last_revision: Option<u64>) -> Value {
    if last_revision.is_some() && value.get("_revision").and_then(Value::as_u64) == last_revision {
        Value::Null
    } else {
        value.clone()
    }
}
#[tauri::command]
fn snapshot(backend: tauri::State<Backend>, last_revision: Option<u64>) -> Value {
    changed_snapshot(&backend.latest.lock().unwrap(), last_revision)
}
fn main() {
    let app = tauri::Builder::default()
        .setup(|app| {
            app.manage(Backend::spawn(app)?);
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![command, snapshot])
        .build(tauri::generate_context!())
        .expect("Could not start Mochi");
    app.run(|handle, event| {
        if matches!(event, tauri::RunEvent::Exit) {
            handle.state::<Backend>().stop();
        }
    });
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn unchanged_polls_skip_the_transcript_but_deliver_changes_and_failures() {
        let state = serde_json::json!({"_revision":7,"conversation":{"messages":["hello"]}});
        assert_eq!(changed_snapshot(&state, None), state);
        assert_eq!(changed_snapshot(&state, Some(6)), state);
        assert!(changed_snapshot(&state, Some(7)).is_null());
        let failed = serde_json::json!({"backend_error":"Service stopped"});
        assert_eq!(changed_snapshot(&failed, Some(7)), failed);
    }
    #[test]
    fn restrict_commands() {
        for raw in [
            r#"{"op":"shutdown"}"#,
            r#"{"op":"listen","value":"true"}"#,
            r#"{"op":"approval","value":{"id":"x","allow":1}}"#,
            r#"{"op":"send","value":"hi","shell":"rm"}"#,
        ] {
            assert!(validate(raw).is_err());
        }
        for raw in [
            r#"{"op":"stop"}"#,
            r#"{"op":"expression","value":"hearts_kiss"}"#,
            r#"{"op":"approval","value":{"id":"x","allow":false}}"#,
        ] {
            assert!(validate(raw).is_ok());
        }
        assert!(validate(&"x".repeat(12001)).is_err());
    }
}
