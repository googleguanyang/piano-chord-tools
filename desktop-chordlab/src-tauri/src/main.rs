#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::sync::Mutex;
use tauri::{LogicalSize, Size, State, Window};

struct MiniState {
    saved_normal_size: Mutex<Option<(f64, f64)>>,
}

#[tauri::command]
fn set_mini_mode(
    window: Window,
    state: State<'_, MiniState>,
    enabled: bool,
    width: f64,
    height: f64,
) -> Result<(), String> {
    if enabled {
        if let Ok(phys) = window.inner_size() {
            let sf = window.scale_factor().unwrap_or(1.0);
            let lw = (phys.width as f64 / sf).max(640.0);
            let lh = (phys.height as f64 / sf).max(540.0);
            if let Ok(mut guard) = state.saved_normal_size.lock() {
                *guard = Some((lw, lh));
            }
        }
        let _ = window.set_min_size(Some(Size::Logical(LogicalSize::new(50.0, 34.0))));
        let _ = window.set_decorations(false);
        let _ = window.set_always_on_top(true);
        let w = width.clamp(50.0, 1400.0);
        let h = height.clamp(34.0, 900.0);
        let _ = window.set_size(Size::Logical(LogicalSize::new(w, h)));
    } else {
        let _ = window.set_always_on_top(false);
        let _ = window.set_decorations(true);
        let _ = window.set_min_size(Some(Size::Logical(LogicalSize::new(640.0, 540.0))));
        let (nw, nh) = state
            .saved_normal_size
            .lock()
            .ok()
            .and_then(|mut g| g.take())
            .unwrap_or((1340.0, 920.0));
        let _ = window.set_size(Size::Logical(LogicalSize::new(nw, nh)));
    }
    Ok(())
}

fn main() {
    tauri::Builder::default()
        .manage(MiniState {
            saved_normal_size: Mutex::new(None),
        })
        .invoke_handler(tauri::generate_handler![set_mini_mode])
        .run(tauri::generate_context!())
        .expect("error while running ChordLab application");
}
