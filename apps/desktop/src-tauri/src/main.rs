#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod bundled_course;
mod compile;
mod debug;
mod run;
mod toolchain_setup;
mod workspace;

use codelearn_tool_core::{build, toolchain};
use compile::{Desktop, DesktopState, Document, Targets, ToolKind, View, lock};
use std::{
    path::PathBuf,
    sync::{
        Mutex,
        atomic::{AtomicBool, Ordering},
    },
};
use tauri::Manager;
use workspace::{
    Course, LibraryView, Preferences, RemovalKind, RemovalResult, Result, Settings, Unit, UnitKey,
    Workspace,
};

async fn with_desktop<T: Send + 'static>(
    app: tauri::AppHandle,
    operation: impl FnOnce(&Mutex<Desktop>) -> Result<T> + Send + 'static,
) -> Result<T> {
    tauri::async_runtime::spawn_blocking(move || app.state::<DesktopState>().operate(operation))
        .await
        .map_err(|e| format!("The operation could not finish: {e}"))?
}

#[tauri::command]
async fn get_workspace_settings(app: tauri::AppHandle) -> Result<Settings> {
    with_desktop(app, |state| Ok(lock(state)?.workspace.settings())).await
}

#[tauri::command]
async fn get_library(app: tauri::AppHandle) -> Result<LibraryView> {
    with_desktop(app, |state| {
        let desktop = lock(state)?;
        desktop.workspace.library_view(desktop.workspace.library()?)
    })
    .await
}

#[tauri::command]
async fn import_learning(
    app: tauri::AppHandle,
    source: PathBuf,
    course: bool,
) -> Result<LibraryView> {
    with_desktop(app, move |state| {
        let desktop = lock(state)?;
        desktop
            .workspace
            .library_view(desktop.workspace.import_learning(source, course)?)
    })
    .await
}

#[tauri::command]
async fn ensure_builtin_course(app: tauri::AppHandle) -> Result<LibraryView> {
    with_desktop(app, |state| {
        let desktop = lock(state)?;
        desktop
            .workspace
            .library_view(bundled_course::ensure_builtin_course(&desktop.workspace)?)
    })
    .await
}

#[tauri::command]
async fn remove_learning(
    app: tauri::AppHandle,
    kind: RemovalKind,
    key: String,
    workspace_token: String,
    allow_missing: bool,
) -> Result<RemovalResult> {
    with_desktop(app, move |state| {
        lock(state)?.remove_learning(kind, &key, &workspace_token, allow_missing)
    })
    .await
}

#[tauri::command]
async fn get_course(app: tauri::AppHandle, key: String) -> Result<Course> {
    with_desktop(app, move |state| lock(state)?.workspace.course(&key)).await
}

#[tauri::command]
async fn get_course_content(
    app: tauri::AppHandle,
    key: String,
    chapter: String,
    block: String,
) -> Result<String> {
    with_desktop(app, move |state| {
        lock(state)?.workspace.content(&key, &chapter, &block)
    })
    .await
}

#[tauri::command]
async fn get_course_image(
    app: tauri::AppHandle,
    key: String,
    chapter: String,
    block: String,
    reference: String,
) -> Result<Vec<u8>> {
    // Reading images does not mutate the selected exercise or its process.
    tauri::async_runtime::spawn_blocking(move || {
        app.state::<DesktopState>()
            .read_image(&key, &chapter, &block, &reference)
    })
    .await
    .map_err(|e| e.to_string())?
}

#[tauri::command]
async fn open_unit(
    app: tauri::AppHandle,
    key: Option<UnitKey>,
    discard_changes: bool,
) -> Result<Option<Unit>> {
    with_desktop(app, move |state| {
        lock(state)?.activate(key, discard_changes)
    })
    .await
}

#[tauri::command]
async fn reset_exercise(app: tauri::AppHandle, discard_changes: bool) -> Result<Unit> {
    with_desktop(app, move |state| lock(state)?.reset(discard_changes)).await
}

#[tauri::command]
async fn restore_toolchains(app: tauri::AppHandle) -> Result<View> {
    with_desktop(app, |state| {
        let mut desktop = lock(state)?;
        desktop.restore_tools();
        Ok(desktop.view())
    })
    .await
}

#[tauri::command]
async fn apply_workspace_settings(
    app: tauri::AppHandle,
    preferences: Preferences,
    discard_changes: bool,
) -> Result<Settings> {
    with_desktop(app, move |state| {
        lock(state)?.apply(preferences, discard_changes)
    })
    .await
}

#[tauri::command]
async fn read_authored_file(
    app: tauri::AppHandle,
    relative_path: String,
    discard_changes: bool,
) -> Result<Document> {
    with_desktop(app, move |state| {
        lock(state)?.open(relative_path, discard_changes)
    })
    .await
}

#[tauri::command]
async fn save_authored_file(
    app: tauri::AppHandle,
    relative_path: String,
    content: String,
) -> Result<Document> {
    with_desktop(app, move |state| lock(state)?.save(&relative_path, content)).await
}

#[tauri::command]
async fn set_editor_dirty(app: tauri::AppHandle, relative_path: String, dirty: bool) -> Result<()> {
    with_desktop(app, move |state| {
        lock(state)?.set_dirty(&relative_path, dirty)
    })
    .await
}

#[tauri::command]
async fn get_compile_state(app: tauri::AppHandle) -> Result<View> {
    with_desktop(app, |state| Ok(lock(state)?.view())).await
}

#[tauri::command]
async fn prepare_close(app: tauri::AppHandle) -> Result<View> {
    with_desktop(app, |state| Ok(lock(state)?.prepare_close())).await
}

#[tauri::command]
async fn set_compile_targets(app: tauri::AppHandle, targets: Targets) -> Result<View> {
    with_desktop(app, move |state| {
        let mut desktop = lock(state)?;
        desktop.set_targets(targets)?;
        Ok(desktop.view())
    })
    .await
}

#[tauri::command]
async fn discover_toolchains(app: tauri::AppHandle) -> Result<View> {
    with_desktop(app, |state| {
        let request = lock(state)?.discovery_request()?;
        let candidates = toolchain::discover(&request);
        let mut desktop = lock(state)?;
        desktop.discovered(candidates);
        Ok(desktop.view())
    })
    .await
}

#[tauri::command]
async fn assess_toolchain_setup(
    app: tauri::AppHandle,
    root: Option<PathBuf>,
    tools: Option<Vec<ToolKind>>,
) -> Result<toolchain_setup::View> {
    with_desktop(app, move |state| {
        toolchain_setup::assess(state, root, tools)
    })
    .await
}

#[tauri::command]
async fn validate_toolchain(app: tauri::AppHandle, tool: ToolKind, path: PathBuf) -> Result<View> {
    with_desktop(app, move |state| {
        if !path.is_absolute() {
            return Err(
                "[codelearn:tool-path] Choose an absolute path to the tool executable".into(),
            );
        }
        let (_, temp) = lock(state)?.workspace.compile_roots()?;
        let validation =
            toolchain::validate(tool.core(), &path, &temp, build::DEFAULT_COMPILE_TIMEOUT);
        let mut desktop = lock(state)?;
        desktop.validated(tool, path, validation);
        Ok(desktop.view())
    })
    .await
}

#[tauri::command]
async fn select_toolchain(app: tauri::AppHandle, id: usize) -> Result<View> {
    with_desktop(app, move |state| {
        let mut desktop = lock(state)?;
        desktop.select_tool(id)?;
        Ok(desktop.view())
    })
    .await
}

#[tauri::command]
async fn compile_sources(app: tauri::AppHandle) -> Result<View> {
    with_desktop(app, |state| {
        let prepared = lock(state)?.prepare_compile()?;
        // The operation guard rejects conflicting commands, while the workspace
        // mutex is released for the entire compiler process.
        let result = build::compile(&prepared.request);
        let mut desktop = lock(state)?;
        desktop.finish_compile(prepared, result);
        Ok(desktop.view())
    })
    .await
}

#[tauri::command]
async fn run_program(app: tauri::AppHandle, stdin: String) -> Result<Result<run::RunOutput>> {
    // Expected validation failures are returned as data, distinct from a lost
    // command waiter. Only the latter needs recovery through get_run_state.
    tauri::async_runtime::spawn_blocking(move || app.state::<DesktopState>().run(stdin))
        .await
        .map_err(|error| format!("The run command could not finish: {error}"))
}

#[tauri::command]
fn stop_run(state: tauri::State<'_, DesktopState>) -> bool {
    state.run_control.stop()
}

#[tauri::command]
fn get_run_state(state: tauri::State<'_, DesktopState>) -> run::RunStatus {
    state.run_control.status()
}

#[tauri::command]
async fn debug_program(
    app: tauri::AppHandle,
    id: String,
    stdin: String,
    breakpoints: Vec<debug::BreakpointRequest>,
) -> Result<Result<debug::DebugOutput>> {
    tauri::async_runtime::spawn_blocking(move || {
        app.state::<DesktopState>().debug(id, stdin, breakpoints)
    })
    .await
    .map_err(|e| format!("The debug command could not finish: {e}"))
}

#[tauri::command]
fn stop_debug(state: tauri::State<'_, DesktopState>, id: String) -> bool {
    state.debug_control.stop(Some(&id))
}

#[tauri::command]
fn get_debug_state(state: tauri::State<'_, DesktopState>) -> debug::DebugStatus {
    state.debug_control.status()
}

#[tauri::command]
async fn debug_action(app: tauri::AppHandle, id: String, action: debug::Action) -> Result<()> {
    tauri::async_runtime::spawn_blocking(move || {
        app.state::<DesktopState>()
            .debug_control
            .command(&id, action)
    })
    .await
    .map_err(|e| e.to_string())?
}

static MAIN_DESTROYED: AtomicBool = AtomicBool::new(false);

fn owns_session(label: &str) -> bool {
    label == "main"
}

// Called only after actual main-window destruction. If the platform cannot
// destroy Help, exit the already-approved application rather than leave an
// orphan Help-only process. Never use this on a cancellable close request.
fn close_orphan_help(app: &tauri::AppHandle) {
    if let Some(help) = app.get_webview_window("help")
        && help.destroy().is_err()
    {
        app.exit(0);
    }
}

fn help_url(locale: &str, theme: &str) -> Result<tauri::WebviewUrl> {
    let page = match locale {
        "en" => "desktop.html",
        "zh-TW" => "desktop.zh-TW.html",
        _ => return Err("Help language must be en or zh-TW".into()),
    };
    match theme {
        "system" | "light" | "dark" => Ok(tauri::WebviewUrl::App(
            format!("help/{page}?theme={theme}").into(),
        )),
        _ => Err("Help theme must be system, light, or dark".into()),
    }
}

fn help_navigation_target(
    main_url: &tauri::Url,
    current_url: &tauri::Url,
    url: &tauri::WebviewUrl,
) -> Result<Option<tauri::Url>> {
    let tauri::WebviewUrl::App(path) = url else {
        return Err("Help requires an application asset".to_owned());
    };
    let target = main_url
        .join(&format!("/{}", path.to_string_lossy()))
        .map_err(|error| error.to_string())?;
    // Do not reload the current page merely to focus Help: retain its chapter.
    // url::Origin is opaque for Linux's tauri:// scheme; comparing opaque
    // origins would reload even the same page on every click.
    Ok((current_url.scheme() != target.scheme()
        || current_url.host_str() != target.host_str()
        || current_url.port_or_known_default() != target.port_or_known_default()
        || current_url.path() != target.path()
        || current_url.query() != target.query())
    .then_some(target))
}

#[tauri::command]
async fn open_help(app: tauri::AppHandle, locale: String, theme: String) -> Result<()> {
    let title = if locale == "zh-TW" {
        "CodeLearn Tool 使用說明"
    } else {
        "CodeLearn Tool Help"
    };
    let url = help_url(&locale, &theme)?;
    tauri::async_runtime::spawn_blocking(move || {
        static HELP_WINDOW: Mutex<()> = Mutex::new(());
        let _guard = HELP_WINDOW.lock().map_err(|error| error.to_string())?;
        if MAIN_DESTROYED.load(Ordering::Acquire) || app.get_webview_window("main").is_none() {
            return Err("Main window is unavailable".into());
        }
        if let Some(window) = app.get_webview_window("help") {
            let main_url = app
                .get_webview_window("main")
                .ok_or("Main window is unavailable")?
                .url()
                .map_err(|error| error.to_string())?;
            let current_url = window.url().map_err(|error| error.to_string())?;
            if let Some(target) = help_navigation_target(&main_url, &current_url, &url)? {
                window.navigate(target).map_err(|error| error.to_string())?;
            }
            window.set_title(title).map_err(|error| error.to_string())?;
            window.show().map_err(|error| error.to_string())?;
            window.set_focus().map_err(|error| error.to_string())?;
        } else {
            tauri::WebviewWindowBuilder::new(&app, "help", url)
                .title(title)
                .inner_size(1200.0, 800.0)
                .resizable(true)
                .prevent_overflow()
                .build()
                .map_err(|error| error.to_string())?;
        }
        // A main-window destruction can race with window creation. Its event
        // cannot take this blocking lock (building schedules GUI-thread work).
        // Whichever side observes the completed creation removes the orphan.
        if MAIN_DESTROYED.load(Ordering::Acquire) || app.get_webview_window("main").is_none() {
            close_orphan_help(&app);
            return Err("Main window is unavailable".into());
        }
        Ok(())
    })
    .await
    .map_err(|error| error.to_string())?
}

fn main() {
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .setup(|app| {
            let paths = app.path();
            app.manage(DesktopState::new(Workspace::load(
                paths.app_config_dir()?.join("workspace-settings.json"),
                paths.app_data_dir()?.join("LearningWorkspace"),
                paths.app_cache_dir()?.join("CodeLearnTemp"),
            )));
            Ok(())
        })
        .on_window_event(|window, event| {
            // Help's X is independent of program and debugger ownership.
            if !owns_session(window.label()) {
                return;
            }
            if let tauri::WindowEvent::Destroyed = event {
                MAIN_DESTROYED.store(true, Ordering::Release);
                close_orphan_help(window.app_handle());
                return;
            }
            if let tauri::WindowEvent::CloseRequested { api, .. } = event
                && (window.state::<DesktopState>().run_control.stop()
                    | window.state::<DesktopState>().debug_control.stop(None))
            {
                // React waits for the result and handles cleanup/unsaved-edit
                // confirmation. A missing frontend waiter cannot terminate the
                // host while its blocking worker still owns a run session.
                api.prevent_close();
            }
        })
        .invoke_handler(|invoke| {
            if !owns_session(invoke.message.webview().label()) {
                invoke
                    .resolver
                    .reject("Only the main window may invoke application commands");
                return true;
            }
            let handler: fn(tauri::ipc::Invoke<tauri::Wry>) -> bool = tauri::generate_handler![
                get_workspace_settings,
                get_library,
                import_learning,
                remove_learning,
                ensure_builtin_course,
                get_course,
                get_course_content,
                get_course_image,
                open_unit,
                reset_exercise,
                restore_toolchains,
                apply_workspace_settings,
                read_authored_file,
                save_authored_file,
                set_editor_dirty,
                get_compile_state,
                prepare_close,
                set_compile_targets,
                discover_toolchains,
                assess_toolchain_setup,
                validate_toolchain,
                select_toolchain,
                compile_sources,
                run_program,
                stop_run,
                get_run_state,
                debug_program,
                stop_debug,
                get_debug_state,
                debug_action,
                open_help,
            ];
            handler(invoke)
        })
        .run(tauri::generate_context!())
        .expect("failed to run CodeLearn Tool");
}

#[cfg(test)]
mod help_tests {
    use super::{help_navigation_target, help_url, owns_session};

    #[test]
    fn only_main_owns_session_and_application_commands() {
        assert!(owns_session("main"));
        assert!(!owns_session("help"));
        assert!(!owns_session("other"));
    }

    #[test]
    fn help_url_accepts_only_bundled_pages_and_supported_themes() {
        for (locale, page) in [("en", "desktop.html"), ("zh-TW", "desktop.zh-TW.html")] {
            for theme in ["system", "light", "dark"] {
                assert_eq!(
                    help_url(locale, theme).unwrap(),
                    tauri::WebviewUrl::App(format!("help/{page}?theme={theme}").into())
                );
            }
        }
        for locale in ["", "zh-CN", "../index.html", "en?x=1"] {
            assert!(help_url(locale, "light").is_err());
        }
        for theme in ["", "auto", "Dark", "light&url=https://example.com"] {
            assert!(help_url("en", theme).is_err());
        }
    }

    #[test]
    fn help_tauri_scheme_preserves_fragment_and_validates_host() {
        let main = tauri::Url::parse("tauri://localhost/").unwrap();
        let page =
            tauri::Url::parse("tauri://localhost/help/desktop.zh-TW.html?theme=system#chapter")
                .unwrap();
        let requested = help_url("zh-TW", "system").unwrap();
        assert!(
            help_navigation_target(&main, &page, &requested)
                .unwrap()
                .is_none()
        );
        let other =
            tauri::Url::parse("tauri://other/help/desktop.zh-TW.html?theme=system").unwrap();
        assert_eq!(
            help_navigation_target(&main, &other, &requested)
                .unwrap()
                .unwrap()
                .as_str(),
            "tauri://localhost/help/desktop.zh-TW.html?theme=system"
        );
    }

    #[test]
    fn help_existing_window_updates_only_when_language_or_theme_changes() {
        let main = tauri::Url::parse("http://tauri.localhost/index.html").unwrap();
        let current =
            tauri::Url::parse("http://tauri.localhost/help/desktop.html?theme=dark#chapter")
                .unwrap();
        assert!(
            help_navigation_target(&main, &current, &help_url("en", "dark").unwrap())
                .unwrap()
                .is_none()
        );
        for (locale, theme, expected) in [
            ("zh-TW", "dark", "desktop.zh-TW.html?theme=dark"),
            ("en", "light", "desktop.html?theme=light"),
            ("en", "system", "desktop.html?theme=system"),
        ] {
            assert_eq!(
                help_navigation_target(&main, &current, &help_url(locale, theme).unwrap())
                    .unwrap()
                    .unwrap()
                    .as_str(),
                format!("http://tauri.localhost/help/{expected}")
            );
        }
        let external =
            tauri::Url::parse("https://example.com/help/desktop.html?theme=dark").unwrap();
        assert_eq!(
            help_navigation_target(&main, &external, &help_url("en", "dark").unwrap())
                .unwrap()
                .unwrap()
                .origin(),
            main.origin()
        );
    }
}
