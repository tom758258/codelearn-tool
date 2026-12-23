//! Course originals, independent exercises, and imported project metadata.
use super::*;
use crate::compile::Targets;
use pulldown_cmark::{Event, Parser, Tag};
use std::collections::{HashMap, HashSet};

#[derive(Clone, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct Course {
    pub id: String,
    pub version: String,
    pub title: String,
    pub chapters: Vec<Chapter>,
}

#[derive(Clone, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct Chapter {
    pub id: String,
    pub title: String,
    pub blocks: Vec<Block>,
}

#[derive(Clone, Deserialize, Serialize)]
#[serde(tag = "kind", rename_all = "snake_case", deny_unknown_fields)]
pub enum Block {
    Content {
        id: String,
        markdown: String,
    },
    Program {
        id: String,
        title: String,
        directory: String,
        files: Vec<String>,
        targets: Targets,
    },
}

impl Block {
    fn id(&self) -> &str {
        match self {
            Self::Content { id, .. } | Self::Program { id, .. } => id,
        }
    }
}

#[derive(Clone, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct CourseEntry {
    pub key: String,
    pub id: String,
    pub version: String,
    pub title: String,
}

#[derive(Clone, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct ProjectEntry {
    pub key: String,
    pub title: String,
    pub targets: Targets,
}

#[derive(Default, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct Library {
    pub courses: Vec<CourseEntry>,
    pub projects: Vec<ProjectEntry>,
}

// Runtime-only information for the list and destructive confirmation. The
// catalog continues to serialize exactly the existing Library fields.
#[derive(Serialize)]
pub struct LibraryView {
    #[serde(flatten)]
    library: Library,
    workspace_token: String,
    protected_courses: Vec<String>,
    missing_copies: Vec<String>,
}

#[derive(Clone, Copy, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum RemovalKind {
    Course,
    Project,
}

#[derive(Serialize)]
pub struct RemovalResult {
    pub library: LibraryView,
    pub warnings: Vec<String>,
}

impl UnitKey {
    pub fn belongs_to(&self, kind: RemovalKind, key: &str) -> bool {
        match (self, kind) {
            (Self::Course { course, .. }, RemovalKind::Course) => course == key,
            (Self::Project { project }, RemovalKind::Project) => project == key,
            _ => false,
        }
    }
}

#[derive(Clone, Debug, Deserialize, Serialize, PartialEq, Eq)]
#[serde(tag = "kind", rename_all = "snake_case", deny_unknown_fields)]
pub enum UnitKey {
    Course {
        course: String,
        chapter: String,
        block: String,
    },
    Project {
        project: String,
    },
}

#[derive(Clone, Serialize)]
pub struct UnitFile {
    pub relative_path: String,
    pub name: String,
}

#[derive(Clone, Serialize)]
pub struct Unit {
    pub key: UnitKey,
    pub title: String,
    pub root: String,
    pub files: Vec<UnitFile>,
    pub directories: Vec<UnitFile>,
    pub targets: Targets,
}

impl Unit {
    pub fn contains(&self, path: &str) -> bool {
        self.files.iter().any(|file| file.relative_path == path)
    }
}

fn identifier(value: &str) -> Result<()> {
    if value.is_empty()
        || value.len() > 48
        || !value
            .bytes()
            .all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'-' || b == b'_')
    {
        return Err("IDs must use 1–48 lowercase letters, digits, hyphens or underscores".into());
    }
    Ok(())
}

// Manifest paths are plain portable paths; command paths preserve native bytes.
fn manifest_path(value: &str, root_allowed: bool) -> Result<PathBuf> {
    if root_allowed && value == "." {
        return Ok(PathBuf::new());
    }
    if value.is_empty()
        || value.split('/').any(|part| {
            part.is_empty()
                || part == "."
                || part == ".."
                || part.ends_with([' ', '.'])
                || part
                    .chars()
                    .any(|c| c.is_control() || "<>:\"\\|?*".contains(c))
        })
    {
        return Err(format!("Invalid course path: {value}"));
    }
    Ok(value.split('/').collect())
}

fn encoded(path: &Path) -> Result<String> {
    path.components()
        .map(|part| {
            let Component::Normal(name) = part else {
                return Err("Invalid relative filename".into());
            };
            #[cfg(unix)]
            let bytes = {
                use std::os::unix::ffi::OsStrExt;
                name.as_bytes()
            };
            #[cfg(not(unix))]
            let bytes = name.to_str().ok_or("Invalid filename encoding")?.as_bytes();
            Ok(percent_encode(bytes, NON_ALPHANUMERIC).to_string())
        })
        .collect::<Result<Vec<_>>>()
        .map(|parts| parts.join("/"))
}

fn joined(root: &str, path: &str) -> Result<String> {
    let path = encoded(&manifest_path(path, true)?)?;
    Ok(if path.is_empty() {
        root.into()
    } else {
        format!("{root}/{path}")
    })
}

fn targets_under(root: &str, targets: &Targets) -> Result<Targets> {
    Ok(Targets {
        primary: targets
            .primary
            .as_ref()
            .map(|p| joined(root, p))
            .transpose()?,
        additional: targets
            .additional
            .iter()
            .map(|p| joined(root, p))
            .collect::<Result<_>>()?,
        includes: targets
            .includes
            .iter()
            .map(|p| joined(root, p))
            .collect::<Result<_>>()?,
    })
}

fn read_course_image(root: &Path, markdown: &str, reference: &str) -> Result<Vec<u8>> {
    let decoded = percent_decode_str(reference)
        .decode_utf8()
        .map_err(|_| "Invalid image path")?;
    if decoded.starts_with('/') || decoded.contains([':', '\\', '\0', '?', '#']) {
        return Err("Images must reference files inside this course".into());
    }
    let mut relative = manifest_path(markdown, false)?
        .parent()
        .unwrap()
        .to_path_buf();
    for part in decoded.split('/') {
        match part {
            ".." => {
                if !relative.pop() {
                    return Err("Image path escapes the course".into());
                }
            }
            "." => (),
            _ => relative.push(manifest_path(part, false)?),
        }
    }
    let bytes = fs::read(checked_path(root, &relative)?).map_err(|e| e.to_string())?;
    if !(bytes.starts_with(b"\x89PNG\r\n\x1a\n")
        || bytes.starts_with(b"\xff\xd8\xff")
        || bytes.starts_with(b"GIF87a")
        || bytes.starts_with(b"GIF89a")
        || (bytes.starts_with(b"RIFF") && bytes.get(8..12) == Some(b"WEBP")))
    {
        return Err("Course images must be PNG, JPEG, GIF or WebP".into());
    }
    Ok(bytes)
}

fn load_course(root: &Path) -> Result<Course> {
    let path = checked_path(root, Path::new("course.json"))?;
    let course: Course = serde_json::from_slice(&fs::read(path).map_err(|e| e.to_string())?)
        .map_err(|e| format!("Invalid course.json: {e}"))?;
    identifier(&course.id)?;
    if course.version.trim().is_empty()
        || course.title.trim().is_empty()
        || course.chapters.is_empty()
    {
        return Err("A course needs a version, title and at least one chapter".into());
    }
    let mut chapters = HashSet::new();
    let mut markdown_files = HashSet::new();
    for chapter in &course.chapters {
        identifier(&chapter.id)?;
        if !chapters.insert(&chapter.id)
            || chapter.title.trim().is_empty()
            || chapter.blocks.is_empty()
        {
            return Err("Chapters need unique IDs, titles and blocks".into());
        }
        let mut blocks = HashSet::new();
        for block in &chapter.blocks {
            identifier(block.id())?;
            if !blocks.insert(block.id()) {
                return Err("Block IDs must be unique in a chapter".into());
            }
            match block {
                Block::Content { markdown, .. } => {
                    let path = checked_path(root, &manifest_path(markdown, false)?)?;
                    if path.extension().is_none_or(|ext| ext != "md") {
                        return Err("Content must reference a Markdown (.md) file".into());
                    }
                    if !markdown_files
                        .insert(same_file::Handle::from_path(&path).map_err(|e| e.to_string())?)
                    {
                        return Err(format!(
                            "Content blocks must use separate Markdown files: {markdown}"
                        ));
                    }
                    let text = fs::read_to_string(path)
                        .map_err(|e| format!("Cannot read course text: {e}"))?;
                    for (event, offset) in Parser::new(&text).into_offset_iter() {
                        if let Event::Start(Tag::Image { dest_url, .. }) = event {
                            read_course_image(root, markdown, &dest_url).map_err(|e| {
                                let line =
                                    text[..offset.start].bytes().filter(|b| *b == b'\n').count()
                                        + 1;
                                format!(
                                    "Invalid image {dest_url:?} in {markdown} at line {line}: {e}"
                                )
                            })?;
                        }
                    }
                }
                Block::Program {
                    title,
                    directory,
                    files,
                    targets,
                    ..
                } => {
                    let directory = checked_path(root, &manifest_path(directory, false)?)?;
                    safe_directory(&directory)?;
                    if title.trim().is_empty() || files.is_empty() || targets.primary.is_none() {
                        return Err(
                            "An exercise needs a title, files and a primary C source".into()
                        );
                    }
                    let mut identities = HashSet::new();
                    for file in files {
                        let path = checked_path(&directory, &manifest_path(file, false)?)?;
                        if !matches!(path.extension().and_then(|e| e.to_str()), Some("c" | "h")) {
                            return Err("Exercise files must be .c or .h sources".into());
                        }
                        if !identities
                            .insert(same_file::Handle::from_path(&path).map_err(|e| e.to_string())?)
                        {
                            return Err("Exercise files cannot be listed twice".into());
                        }
                        fs::read_to_string(path)
                            .map_err(|e| format!("Cannot read exercise source: {e}"))?;
                    }
                    let mut selected = HashSet::new();
                    for file in targets.primary.iter().chain(&targets.additional) {
                        if !files.contains(file) || !file.ends_with(".c") || !selected.insert(file)
                        {
                            return Err(
                                "Compile sources must be distinct .c files listed in the exercise"
                                    .into(),
                            );
                        }
                    }
                    let mut includes = HashSet::new();
                    for include in &targets.includes {
                        let path = manifest_path(include, true)?;
                        safe_directory(&checked_path(&directory, &path)?)?;
                        if !includes.insert(path.clone()) {
                            return Err("Include directories cannot be listed twice".into());
                        }
                        if !files
                            .iter()
                            .any(|f| manifest_path(f, false).is_ok_and(|f| f.starts_with(&path)))
                        {
                            return Err("Include directories must contain exercise files".into());
                        }
                    }
                }
            }
        }
    }
    Ok(course)
}

// Identify every entry before mutating anything. Cleanup removes only
// identified entries (not an unchecked recursive tree). An unknown entry
// prevents deleting its parent directory and is reported as retained.
struct RemovalEntry {
    relative: PathBuf,
    identity: RemovalIdentity,
    directory: bool,
}
struct RemovalTree {
    original: PathBuf,
    entries: Vec<RemovalEntry>,
}
struct StagedRemoval {
    tree: RemovalTree,
    holding: PathBuf,
    identity: RemovalIdentity,
}

// Runtime snapshot only. A list token binds the confirmation to the observed
// registrations and the directory identities (or confirmed absence).
pub(super) struct ObservedLibrary {
    token: String,
    copies: HashMap<PathBuf, CopyObservation>,
    registrations: HashMap<String, RegistrationIdentity>,
}

type RegistrationIdentity = (String, Option<(String, String)>);
type CopyIdentity = Result<Option<Arc<RemovalIdentity>>>;

struct CopyObservation {
    // Never replace an expected identity with an error, absence or different
    // directory on refresh. A first invalid observation is also fail-closed.
    expected: CopyIdentity,
    displayed: CopyIdentity,
}

impl CopyObservation {
    fn permits(&self, current: &Option<Arc<RemovalIdentity>>) -> bool {
        matches!(&self.displayed, Ok(displayed) if displayed == current)
            && matches!(&self.expected, Ok(expected) if current.is_none() || expected == current)
    }
}

fn observe_copy(path: &Path) -> CopyIdentity {
    match fs::symlink_metadata(path) {
        Err(e) if e.kind() == io::ErrorKind::NotFound => Ok(None),
        Err(e) => Err(e.to_string()),
        Ok(_) => {
            check_absolute_chain(path)?;
            safe_directory(path)?;
            Ok(Some(Arc::new(
                RemovalIdentity::from_path(path).map_err(|e| e.to_string())?,
            )))
        }
    }
}

fn item_key(key: &str) -> Result<()> {
    identifier(key)?;
    if !key.strip_prefix("item-").is_some_and(|suffix| {
        !suffix.is_empty()
            && suffix
                .bytes()
                .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
    }) {
        return Err("[codelearn:remove-invalid] Invalid registered item key".into());
    }
    Ok(())
}

fn capture_tree(root: &Path) -> Result<Vec<RemovalEntry>> {
    fn visit(root: &Path, relative: &Path, entries: &mut Vec<RemovalEntry>) -> Result<()> {
        let path = checked_path(root, relative)?;
        let metadata = safe_metadata(&path)?;
        entries.push(RemovalEntry {
            relative: relative.into(),
            identity: RemovalIdentity::from_path(&path).map_err(|e| e.to_string())?,
            directory: metadata.is_dir(),
        });
        if metadata.is_dir() {
            for entry in fs::read_dir(path).map_err(|e| e.to_string())? {
                visit(
                    root,
                    &relative.join(entry.map_err(|e| e.to_string())?.file_name()),
                    entries,
                )?;
            }
        }
        Ok(())
    }
    safe_directory(root)?;
    let mut entries = Vec::new();
    visit(root, Path::new(""), &mut entries)?;
    entries.sort_by(|a, b| a.relative.cmp(&b.relative));
    Ok(entries)
}

fn verify_tree(root: &Path, entries: &[RemovalEntry]) -> Result<()> {
    let current = capture_tree(root)?;
    if current.len() != entries.len()
        || current.iter().zip(entries).any(|(a, b)| {
            a.relative != b.relative || a.identity != b.identity || a.directory != b.directory
        })
    {
        return Err(format!(
            "Removal tree changed; retained at {}",
            root.display()
        ));
    }
    Ok(())
}

fn vacant(path: &Path) -> Result<()> {
    match fs::symlink_metadata(path) {
        Err(e) if e.kind() == io::ErrorKind::NotFound => Ok(()),
        Err(e) => Err(e.to_string()),
        Ok(_) => Err(format!(
            "Destination already exists; retained data: {}",
            path.display()
        )),
    }
}

impl StagedRemoval {
    fn staged(&self) -> PathBuf {
        self.holding.join("copy")
    }

    fn verify_holding(&self) -> Result<()> {
        check_absolute_chain(&self.holding)?;
        safe_directory(&self.holding)?;
        if RemovalIdentity::from_path(&self.holding).map_err(|e| e.to_string())? != self.identity {
            return Err(format!(
                "Removal staging directory changed: {}",
                self.holding.display()
            ));
        }
        Ok(())
    }

    fn restore(&self, workspace: &Workspace) -> Result<()> {
        workspace.check_removal_roots()?;
        self.verify_holding()?;
        verify_tree(&self.staged(), &self.tree.entries)?;
        vacant(&self.tree.original)?;
        // No existing destination is ever deliberately overwritten. These
        // identity checks are not a lock against hostile external processes.
        fs::rename(self.staged(), &self.tree.original).map_err(|e| e.to_string())?;
        verify_tree(&self.tree.original, &self.tree.entries)?;
        fs::remove_dir(&self.holding).map_err(|e| e.to_string())
    }

    fn cleanup(mut self, workspace: &Workspace) -> Result<()> {
        workspace.check_removal_roots()?;
        self.verify_holding()?;
        let staged = self.staged();
        verify_tree(&staged, &self.tree.entries)?;
        while let Some(entry) = self.tree.entries.pop() {
            workspace.check_removal_roots()?;
            self.verify_holding()?;
            let path = checked_path(&staged, &entry.relative)?;
            if RemovalIdentity::from_path(&path).map_err(|e| e.to_string())? != entry.identity {
                return Err(format!("Entry changed; retained at {}", path.display()));
            }
            if entry.directory {
                fs::remove_dir(&path)
            } else {
                fs::remove_file(&path)
            }
            .map_err(|e| format!("Cannot clean {}: {e}", path.display()))?;
        }
        self.verify_holding()?;
        fs::remove_dir(&self.holding).map_err(|e| e.to_string())
    }
}

impl Workspace {
    fn check_removal_roots(&self) -> Result<()> {
        let roots = self.active.as_ref().map_err(Clone::clone)?;
        for (path, identity) in roots.identities.iter() {
            check_absolute_chain(path)?;
            if !safe_metadata(path)?.is_dir()
                || &RemovalIdentity::from_path(path).map_err(|e| e.to_string())? != identity
            {
                return Err("[codelearn:workspace-changed] Workspace directory identity changed; apply settings again".into());
            }
        }
        self.area(Area::Library)?;
        Ok(())
    }

    fn snapshot_library(&self, library: Library) -> Result<(LibraryView, ObservedLibrary)> {
        self.check_removal_roots()?;
        let roots = self.active.as_ref().map_err(Clone::clone)?;
        let (id, version) = crate::bundled_course::builtin_identity()?;
        let protected_courses = library
            .courses
            .iter()
            .filter(|c| c.id == id && c.version == version)
            .map(|c| c.key.clone())
            .collect();
        static NEXT_LIST: AtomicU64 = AtomicU64::new(0);
        let token = format!(
            "{}-{:x}",
            roots.token,
            NEXT_LIST.fetch_add(1, Ordering::Relaxed)
        );
        let mut observed = ObservedLibrary {
            token: token.clone(),
            copies: HashMap::new(),
            registrations: HashMap::new(),
        };
        // A refresh following a failed removal is not permission to adopt a
        // different directory at the same registered path. A missing copy
        // may be explicitly confirmed from a fresh list; an existing foreign
        // directory remains ineligible within this workspace session.
        let prior = self.observed_library.borrow();
        let observe = |path: &Path, displayed: CopyIdentity| {
            let expected = prior
                .as_ref()
                .and_then(|list| list.copies.get(path))
                .map_or_else(|| displayed.clone(), |previous| previous.expected.clone());
            CopyObservation {
                expected,
                displayed,
            }
        };
        let mut missing_copies = Vec::new();
        for (key, title, course) in library
            .courses
            .iter()
            .map(|c| (&c.key, &c.title, Some((c.id.clone(), c.version.clone()))))
            .chain(library.projects.iter().map(|p| (&p.key, &p.title, None)))
        {
            item_key(key)?;
            let required = if course.is_some() {
                Area::Imported
            } else {
                Area::Authored
            };
            let path = self.area(required)?.join(key);
            let identity = observe_copy(&path);
            if matches!(&identity, Ok(None)) {
                missing_copies.push(key.clone());
            }
            observed
                .copies
                .insert(path.clone(), observe(&path, identity));
            if course.is_some() {
                let path = self.area(Area::Authored)?.join(key);
                observed
                    .copies
                    .insert(path.clone(), observe(&path, observe_copy(&path)));
            }
            observed
                .registrations
                .insert(key.clone(), (title.clone(), course));
        }
        Ok((
            LibraryView {
                library,
                workspace_token: token,
                protected_courses,
                missing_copies,
            },
            observed,
        ))
    }

    pub fn library_view(&self, library: Library) -> Result<LibraryView> {
        let (view, observed) = self.snapshot_library(library)?;
        *self.observed_library.borrow_mut() = Some(observed);
        Ok(view)
    }

    pub fn remove_learning(
        &self,
        kind: RemovalKind,
        key: &str,
        token: &str,
        allow_missing: bool,
    ) -> Result<RemovalResult> {
        self.remove_with_commit(kind, key, token, allow_missing, |library| {
            self.save_library(library)
        })
    }

    fn stage_removal(&self, tree: RemovalTree) -> Result<StagedRemoval> {
        self.check_removal_roots()?;
        verify_tree(&tree.original, &tree.entries)?;
        let holding = tempfile::Builder::new()
            .prefix(".codelearn-remove-")
            .tempdir_in(tree.original.parent().ok_or("Invalid removal area")?)
            .map_err(|e| e.to_string())?
            .keep();
        let identity = RemovalIdentity::from_path(&holding).map_err(|e| {
            format!(
                "Cannot identify staging {}; retained: {e}",
                holding.display()
            )
        })?;
        let entry = StagedRemoval {
            tree,
            holding,
            identity,
        };
        let result = (|| {
            self.check_removal_roots()?;
            entry.verify_holding()?;
            verify_tree(&entry.tree.original, &entry.tree.entries)?;
            vacant(&entry.staged())?;
            fs::rename(&entry.tree.original, entry.staged())
                .map_err(|e| format!("Cannot stage removal: {e}"))
        })();
        if let Err(mut error) = result {
            if let Err(cleanup) = self
                .check_removal_roots()
                .and_then(|()| entry.verify_holding())
                .and_then(|()| fs::remove_dir(&entry.holding).map_err(|e| e.to_string()))
            {
                error.push_str(&format!(
                    "; staging retained at {}: {cleanup}",
                    entry.holding.display()
                ));
            }
            return Err(error);
        }
        Ok(entry)
    }

    fn remove_with_commit(
        &self,
        kind: RemovalKind,
        key: &str,
        token: &str,
        allow_missing: bool,
        commit: impl FnOnce(&Library) -> Result<()>,
    ) -> Result<RemovalResult> {
        self.remove_with_operations(kind, key, token, allow_missing, Self::stage_removal, commit)
    }

    fn remove_with_operations(
        &self,
        kind: RemovalKind,
        key: &str,
        token: &str,
        allow_missing: bool,
        mut stage: impl FnMut(&Self, RemovalTree) -> Result<StagedRemoval>,
        commit: impl FnOnce(&Library) -> Result<()>,
    ) -> Result<RemovalResult> {
        self.check_removal_roots()?;
        let observation = self.observed_library.borrow();
        let observed = observation.as_ref().filter(|o| o.token == token);
        let Some(observed) = observed else {
            return Err(
                "[codelearn:remove-invalid] The workspace selection or displayed list changed; refresh the list"
                    .into(),
            );
        };
        item_key(key)?;
        let catalog = checked_path(&self.area(Area::Library)?, Path::new("catalog.json"))?;
        let catalog_identity = RemovalIdentity::from_path(&catalog).map_err(|e| e.to_string())?;
        let bytes = fs::read(&catalog).map_err(|e| e.to_string())?;
        let mut library: Library = serde_json::from_slice(&bytes)
            .map_err(|e| format!("Cannot read course/project list: {e}"))?;
        let mut keys = HashSet::new();
        let mut versions = HashSet::new();
        for course in &library.courses {
            identifier(&course.id)?;
            if course.version.trim().is_empty() || course.title.trim().is_empty() {
                return Err("[codelearn:remove-invalid] Invalid registered course metadata".into());
            }
            if !versions.insert((&course.id, &course.version)) {
                return Err("[codelearn:remove-invalid] Ambiguous course registrations".into());
            }
        }
        for registered in library
            .courses
            .iter()
            .map(|c| &c.key)
            .chain(library.projects.iter().map(|p| &p.key))
        {
            item_key(registered)?;
            if !keys.insert(registered) {
                return Err("[codelearn:remove-invalid] Duplicate or conflicting item keys".into());
            }
        }
        let mut removed_course = None;
        match kind {
            RemovalKind::Course => {
                let (id, version) = crate::bundled_course::builtin_identity()?;
                let index = library
                    .courses
                    .iter()
                    .position(|c| c.key == key)
                    .ok_or("[codelearn:course-unavailable] Course is no longer available")?;
                let entry = &library.courses[index];
                if entry.id == id && entry.version == version {
                    return Err(
                        "[codelearn:remove-builtin] The current built-in course cannot be removed"
                            .into(),
                    );
                }
                removed_course = Some((entry.id.clone(), entry.version.clone()));
                if observed.registrations.get(key)
                    != Some(&(entry.title.clone(), removed_course.clone()))
                {
                    return Err(
                        "[codelearn:remove-invalid] Registered course changed; refresh the list"
                            .into(),
                    );
                }
                library.courses.remove(index);
            }
            RemovalKind::Project => {
                let index = library
                    .projects
                    .iter()
                    .position(|p| p.key == key)
                    .ok_or("[codelearn:project-unavailable] Project is no longer available")?;
                if observed.registrations.get(key)
                    != Some(&(library.projects[index].title.clone(), None))
                {
                    return Err(
                        "[codelearn:remove-invalid] Registered project changed; refresh the list"
                            .into(),
                    );
                }
                library.projects.remove(index);
            }
        }
        let areas: &[(Area, bool)] = match kind {
            RemovalKind::Course => &[(Area::Imported, true), (Area::Authored, false)],
            RemovalKind::Project => &[(Area::Authored, true)],
        };
        let mut trees = Vec::new();
        for (area, required) in areas {
            let original = self.area(*area)?.join(key);
            let current = observe_copy(&original)?;
            if !observed
                .copies
                .get(&original)
                .is_some_and(|copy| copy.permits(&current))
            {
                return Err("[codelearn:remove-invalid] Registered copy changed since the list was displayed; inspect the workspace before retrying".into());
            }
            match fs::symlink_metadata(&original) {
                Err(e) if e.kind() == io::ErrorKind::NotFound => {
                    if current.is_some() {
                        return Err(
                            "[codelearn:remove-invalid] Registered copy changed during removal"
                                .into(),
                        );
                    }
                    if *required && !allow_missing {
                        return Err("[codelearn:remove-missing] A registered copy is missing. Check the refreshed list and confirm again".into());
                    }
                }
                Err(e) => return Err(e.to_string()),
                Ok(_) => {
                    if *required && allow_missing {
                        return Err("[codelearn:remove-invalid] A missing copy reappeared; check the refreshed list and confirm again".into());
                    }
                    let entries = capture_tree(&original)?;
                    if !matches!(&current, Some(expected) if &entries[0].identity == expected.as_ref())
                    {
                        return Err(
                            "[codelearn:remove-invalid] Registered copy changed during removal"
                                .into(),
                        );
                    }
                    if matches!(area, Area::Imported)
                        && let Some((id, version)) = &removed_course
                    {
                        let path = checked_path(&original, Path::new("course.json"))?;
                        let manifest: Course =
                            serde_json::from_slice(&fs::read(path).map_err(|e| e.to_string())?)
                                .map_err(|e| e.to_string())?;
                        if &manifest.id != id || &manifest.version != version {
                            return Err(
                                "[codelearn:remove-invalid] Registered course identity changed"
                                    .into(),
                            );
                        }
                        verify_tree(&original, &entries)?;
                    }
                    trees.push(RemovalTree { entries, original });
                }
            }
        }
        drop(observation);
        let (next_view, next_observed) = self.snapshot_library(library)?;
        let mut staged: Vec<StagedRemoval> = Vec::new();
        let result = (|| {
            for tree in trees {
                let entry = stage(self, tree)?;
                staged.push(entry);
                let last = staged.last().unwrap();
                last.verify_holding()?;
                verify_tree(&last.staged(), &last.tree.entries)?;
            }
            self.check_removal_roots()?;
            for item in &staged {
                item.verify_holding()?;
                verify_tree(&item.staged(), &item.tree.entries)?;
            }
            check_absolute_chain(&catalog)?;
            if RemovalIdentity::from_path(&catalog).map_err(|e| e.to_string())? != catalog_identity
                || fs::read(&catalog).map_err(|e| e.to_string())? != bytes
            {
                return Err("Course/project list changed during removal".into());
            }
            commit(&next_view.library)
        })();
        if let Err(mut error) = result {
            let mut rollback_failed = false;
            for item in staged.iter().rev() {
                if let Err(rollback) = item.restore(self) {
                    rollback_failed = true;
                    error.push_str(&format!(
                        "; rollback failed, inspect {}: {rollback}",
                        item.holding.display()
                    ));
                }
            }
            if rollback_failed {
                error = format!("[codelearn:remove-rollback] {error}");
            }
            return Err(error);
        }
        *self.observed_library.borrow_mut() = Some(next_observed);
        let mut warnings = Vec::new();
        for item in staged {
            let location = item.holding.display().to_string();
            if let Err(error) = item.cleanup(self) {
                warnings.push(format!("{location}: {error}"));
            }
        }
        Ok(RemovalResult {
            library: next_view,
            warnings,
        })
    }
}

impl Workspace {
    pub fn library(&self) -> Result<Library> {
        let root = self.area(Area::Library)?;
        let path = root.join("catalog.json");
        match fs::symlink_metadata(&path) {
            Err(e) if e.kind() == io::ErrorKind::NotFound => Ok(Library::default()),
            Err(e) => Err(e.to_string()),
            Ok(_) => {
                checked_path(&root, Path::new("catalog.json"))?;
                let library: Library =
                    serde_json::from_slice(&fs::read(path).map_err(|e| e.to_string())?)
                        .map_err(|e| format!("Cannot read course/project list: {e}"))?;
                for key in library
                    .courses
                    .iter()
                    .map(|c| &c.key)
                    .chain(library.projects.iter().map(|p| &p.key))
                {
                    identifier(key)?;
                }
                Ok(library)
            }
        }
    }

    fn save_library(&self, library: &Library) -> Result<()> {
        let root = self.area(Area::Library)?;
        let path = root.join("catalog.json");
        if path.exists() {
            checked_path(&root, Path::new("catalog.json"))?;
        }
        let mut file = tempfile::NamedTempFile::new_in(&root).map_err(|e| e.to_string())?;
        serde_json::to_writer_pretty(&mut file, library).map_err(|e| e.to_string())?;
        file.write_all(b"\n")
            .and_then(|()| file.as_file().sync_all())
            .map_err(|e| e.to_string())?;
        file.persist(path)
            .map_err(|e| format!("Cannot save course/project list: {e}"))?;
        Ok(())
    }

    pub fn import_learning(&self, source: PathBuf, course: bool) -> Result<Library> {
        if !source.is_absolute() {
            return Err("[codelearn:absolute-folder] Choose an absolute folder path".into());
        }
        check_absolute_chain(&source)?;
        safe_directory(&source)?;
        let source = canonical(&source)?;
        let mut library = self.library()?;
        let parsed = if course {
            Some(load_course(&source)?)
        } else {
            None
        };
        if let Some(c) = &parsed
            && library
                .courses
                .iter()
                .any(|p| p.id == c.id && p.version == c.version)
        {
            return Err(
                "[codelearn:course-duplicate] This course version is already imported. Existing exercises were preserved".into(),
            );
        }
        let key = format!(
            "item-{:x}",
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .map_err(|e| e.to_string())?
                .as_nanos()
        );
        let destination = self
            .area(if course {
                Area::Imported
            } else {
                Area::Authored
            })?
            .join(&key);
        if contains_path(&source, &destination)? {
            return Err(
                "[codelearn:import-overlap] The selected folder contains the workspace destination"
                    .into(),
            );
        }
        copy_new(&source, &destination)?;
        let register = (|| {
            if let Some(before) = parsed {
                let after = load_course(&destination)?;
                if serde_json::to_vec(&before).unwrap() != serde_json::to_vec(&after).unwrap() {
                    return Err("Course changed during import".into());
                }
                library.courses.push(CourseEntry {
                    key: key.clone(),
                    id: after.id,
                    version: after.version,
                    title: after.title,
                });
            } else {
                library.projects.push(ProjectEntry {
                    key: key.clone(),
                    title: source.file_name().unwrap().to_string_lossy().into_owned(),
                    targets: Targets::default(),
                });
            }
            self.save_library(&library)
        })();
        register.map_err(|e| {
            format!(
                "{e}. The unregistered copy was retained at {}",
                destination.display()
            )
        })?;
        Ok(library)
    }

    pub fn course(&self, key: &str) -> Result<Course> {
        let library = self.library()?;
        let entry = library
            .courses
            .iter()
            .find(|c| c.key == key)
            .ok_or("[codelearn:course-unavailable] Course is no longer available")?;
        let root = checked_path(&self.area(Area::Imported)?, Path::new(key))?;
        let course = load_course(&root)?;
        if entry.id != course.id || entry.version != course.version {
            return Err("Course identity changed on disk".into());
        }
        Ok(course)
    }

    pub fn content(&self, key: &str, chapter: &str, block: &str) -> Result<String> {
        let course = self.course(key)?;
        let Block::Content { markdown, .. } = find_block(&course, chapter, block)? else {
            return Err("Choose a reading section".into());
        };
        let root = checked_path(&self.area(Area::Imported)?, Path::new(key))?;
        fs::read_to_string(checked_path(&root, &manifest_path(markdown, false)?)?)
            .map_err(|e| e.to_string())
    }

    pub fn image(&self, key: &str, chapter: &str, block: &str, reference: &str) -> Result<Vec<u8>> {
        let course = self.course(key)?;
        let Block::Content { markdown, .. } = find_block(&course, chapter, block)? else {
            return Err("Choose a reading section".into());
        };
        let root = checked_path(&self.area(Area::Imported)?, Path::new(key))?;
        read_course_image(&root, markdown, reference)
    }

    pub fn unit(&self, key: UnitKey) -> Result<Unit> {
        match &key {
            UnitKey::Project { project } => {
                let library = self.library()?;
                let entry = library
                    .projects
                    .iter()
                    .find(|p| &p.key == project)
                    .ok_or("[codelearn:project-unavailable] Project is no longer available")?;
                let mut unit = Unit {
                    key: key.clone(),
                    title: entry.title.clone(),
                    root: project.clone(),
                    files: vec![],
                    directories: vec![],
                    targets: entry.targets.clone(),
                };
                self.collect_files(project, project, &mut unit)?;
                Ok(unit)
            }
            UnitKey::Course {
                course: course_key,
                chapter,
                block,
            } => {
                let course = self.course(course_key)?;
                let Block::Program {
                    title,
                    directory,
                    files,
                    targets,
                    ..
                } = find_block(&course, chapter, block)?
                else {
                    return Err("[codelearn:choose-exercise] Choose an exercise".into());
                };
                let relative = format!("{course_key}/chapter-{chapter}/exercise-{block}");
                let authored = self.area(Area::Authored)?;
                if !authored.join(&relative).exists() {
                    self.copy_exercise(course_key, directory, files, &relative)?;
                }
                self.authored_path(&relative, true)?;
                let files = files
                    .iter()
                    .map(|file| {
                        let path = joined(&relative, file)?;
                        self.authored_path(&path, false)?;
                        Ok(UnitFile {
                            relative_path: path,
                            name: file.clone(),
                        })
                    })
                    .collect::<Result<_>>()?;
                Ok(Unit {
                    key: key.clone(),
                    title: title.clone(),
                    root: relative.clone(),
                    files,
                    directories: vec![],
                    targets: targets_under(&relative, targets)?,
                })
            }
        }
    }

    fn collect_files(&self, root: &str, directory: &str, unit: &mut Unit) -> Result<()> {
        unit.directories.push(UnitFile {
            relative_path: directory.into(),
            name: if directory == root {
                ".".into()
            } else {
                self.display_relative(&directory[root.len() + 1..])?
            },
        });
        for entry in self.list(Area::Authored, directory)?.entries {
            if entry.blocked {
                return Err("The project contains an unsupported link or special file".into());
            }
            if entry.is_directory {
                self.collect_files(root, &entry.relative_path, unit)?;
            } else if matches!(
                Path::new(&entry.name).extension().and_then(|e| e.to_str()),
                Some("c" | "h" | "txt")
            ) {
                unit.files.push(UnitFile {
                    name: self.display_relative(&entry.relative_path[root.len() + 1..])?,
                    relative_path: entry.relative_path,
                });
            }
        }
        Ok(())
    }

    pub fn source_files(&self, unit: &Unit) -> Result<Vec<UnitFile>> {
        let mut snapshot = unit.clone();
        snapshot.files.clear();
        snapshot.directories.clear();
        self.collect_files(&unit.root, &unit.root, &mut snapshot)?;
        Ok(snapshot.files)
    }

    fn copy_exercise(
        &self,
        course: &str,
        directory: &str,
        files: &[String],
        relative: &str,
    ) -> Result<()> {
        let imported = checked_path(&self.area(Area::Imported)?, Path::new(course))?;
        let original = checked_path(&imported, &manifest_path(directory, false)?)?;
        let authored = self.area(Area::Authored)?;
        let destination = authored.join(relative);
        let mut created = Vec::new();
        let result = (|| {
            for file in files {
                let file = manifest_path(file, false)?;
                let output = destination.join(&file);
                let mut parent = authored.clone();
                for part in output
                    .parent()
                    .unwrap()
                    .strip_prefix(&authored)
                    .unwrap()
                    .components()
                {
                    parent.push(part);
                    if parent.exists() {
                        safe_directory(&parent)?;
                    } else {
                        create_directory(&parent, &mut created)?;
                    }
                }
                copy_entry(&checked_path(&original, &file)?, &output, &mut created)?;
            }
            Ok(())
        })();
        let course_root = authored.join(course);
        // Only an exclusively created root is trustworthy new app-owned data.
        // Capture its identity while the Created handle still identifies it;
        // opening an exercise inside an existing foreign directory is not proof.
        let created_course_root = if result.is_ok() {
            created
                .iter()
                .find(|entry| entry.path == course_root)
                .and_then(|entry| {
                    let current = same_file::Handle::from_path(&course_root).ok()?;
                    if current != entry.identity {
                        return None;
                    }
                    observe_copy(&course_root).ok().flatten()
                })
        } else {
            None
        };
        let result = finish_copy(result, created);
        if result.is_ok()
            && let Some(identity) = created_course_root
            && let Some(observed) = self.observed_library.borrow_mut().as_mut()
            && let Some(copy) = observed.copies.get_mut(&course_root)
        {
            copy.expected = Ok(Some(identity.clone()));
            copy.displayed = Ok(Some(identity));
        }
        result
    }

    pub fn reset_exercise(&self, key: &UnitKey) -> Result<Unit> {
        let UnitKey::Course {
            course: course_key,
            chapter,
            block,
        } = key
        else {
            return Err("Reset is available only for course exercises".into());
        };
        let course = self.course(course_key)?;
        let Block::Program {
            directory, files, ..
        } = find_block(&course, chapter, block)?
        else {
            return Err("[codelearn:choose-exercise] Choose an exercise".into());
        };
        let unit = self.unit(key.clone())?;
        let original = checked_path(
            &self.area(Area::Imported)?.join(course_key),
            &manifest_path(directory, false)?,
        )?;
        // Preflight every replacement; unknown extra files are never removed.
        let replacements = files
            .iter()
            .map(|file| {
                let path = joined(&unit.root, file)?;
                let content =
                    fs::read_to_string(checked_path(&original, &manifest_path(file, false)?)?)
                        .map_err(|e| e.to_string())?;
                let expected = self.read_authored(&path)?;
                if safe_metadata(&self.authored_path(&path, false)?)?
                    .permissions()
                    .readonly()
                {
                    return Err(
                        "[codelearn:reset-readonly] Cannot reset a read-only exercise file".into(),
                    );
                }
                Ok((path, content, expected))
            })
            .collect::<Result<Vec<_>>>()?;
        for (path, content, expected) in replacements {
            self.save_authored(&path, &content, &expected)
                .map_err(|e| {
                    format!(
                        "Reset did not finish; some exercise files may already be restored. {e}"
                    )
                })?;
        }
        Ok(unit)
    }

    pub fn save_project_targets(&self, key: &UnitKey, targets: &Targets) -> Result<()> {
        let UnitKey::Project { project } = key else {
            return Err("Course compile sources are provided by the course".into());
        };
        let mut library = self.library()?;
        let entry = library
            .projects
            .iter_mut()
            .find(|p| &p.key == project)
            .ok_or("[codelearn:project-unavailable] Project is no longer available")?;
        entry.targets = targets.clone();
        self.save_library(&library)
    }
}

fn find_block<'a>(course: &'a Course, chapter: &str, block: &str) -> Result<&'a Block> {
    course
        .chapters
        .iter()
        .find(|c| c.id == chapter)
        .and_then(|c| c.blocks.iter().find(|b| b.id() == block))
        .ok_or("The course section is no longer available".into())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn fixture() -> (tempfile::TempDir, Workspace, PathBuf) {
        let (directory, workspace) = super::super::tests::fixture();
        let source = directory.path().canonicalize().unwrap().join("course");
        let example = PathBuf::from(env!("CARGO_MANIFEST_DIR"))
            .join("../../../examples/first-steps")
            .canonicalize()
            .unwrap();
        copy_new(&example, &source).unwrap();
        (directory, workspace, source)
    }

    fn token(workspace: &Workspace) -> String {
        if let Ok(library) = workspace.library()
            && let Ok(view) = workspace.library_view(library)
        {
            return view.workspace_token;
        }
        workspace
            .observed_library
            .borrow()
            .as_ref()
            .map(|o| o.token.clone())
            .unwrap_or_default()
    }

    #[test]
    fn removal_rejects_registered_directory_replacements_after_list_observed() {
        let (_dir, workspace, source) = fixture();
        let course = workspace
            .import_learning(source.clone(), true)
            .unwrap()
            .courses[0]
            .key
            .clone();
        let project = workspace
            .import_learning(source.clone(), false)
            .unwrap()
            .projects[0]
            .key
            .clone();
        let authored = workspace.area(Area::Authored).unwrap();
        let imported = workspace.area(Area::Imported).unwrap();
        let mut observed = token(&workspace);
        // The legitimate first exercise creates Authored/<course> after the list.
        workspace
            .unit(UnitKey::Course {
                course: course.clone(),
                chapter: "basics".into(),
                block: "hello".into(),
            })
            .unwrap();
        let catalog = workspace.area(Area::Library).unwrap().join("catalog.json");
        let bytes = fs::read(&catalog).unwrap();
        for (index, (kind, key, path)) in [
            (RemovalKind::Project, &project, authored.join(&project)),
            (RemovalKind::Course, &course, authored.join(&course)),
            (RemovalKind::Course, &course, imported.join(&course)),
        ]
        .into_iter()
        .enumerate()
        {
            let original = path.with_file_name("saved-original");
            fs::rename(&path, &original).unwrap();
            // A real arbitrary directory, not a link. Even a valid matching
            // imported manifest must not authorize deletion of this new copy.
            copy_new(&source, &path).unwrap();
            fs::write(path.join("foreign-sentinel"), b"keep").unwrap();
            let error = workspace
                .remove_learning(kind, key, &observed, false)
                .err()
                .unwrap();
            assert!(error.contains("changed"), "{error}");
            assert_eq!(fs::read(path.join("foreign-sentinel")).unwrap(), b"keep");
            assert_eq!(fs::read(&catalog).unwrap(), bytes);
            observed = token(&workspace);
            assert!(
                workspace
                    .remove_learning(kind, key, &observed, false)
                    .is_err()
            );
            assert_eq!(fs::read(path.join("foreign-sentinel")).unwrap(), b"keep");
            fs::rename(&path, path.with_file_name(format!("foreign-{index}"))).unwrap();
            fs::rename(&original, &path).unwrap();
            observed = token(&workspace);
        }
        // A fresh list confirms the original observed registration can still be removed.
        workspace
            .remove_learning(RemovalKind::Course, &course, &observed, false)
            .unwrap();
        assert!(!authored.join(&course).exists());
        assert!(!imported.join(&course).exists());
        assert!(authored.join(&project).exists());
        assert!(
            workspace
                .remove_learning(RemovalKind::Project, &project, &observed, false)
                .is_err()
        );
        let refreshed = token(&workspace);
        workspace
            .remove_learning(RemovalKind::Project, &project, &refreshed, false)
            .unwrap();
    }

    #[test]
    fn removal_refresh_cannot_adopt_foreign_directory_after_invalid_or_missing_copy() {
        let (_dir, workspace, source) = fixture();
        let course = workspace
            .import_learning(source.clone(), true)
            .unwrap()
            .courses[0]
            .key
            .clone();
        let project = workspace
            .import_learning(source.clone(), false)
            .unwrap()
            .projects[0]
            .key
            .clone();
        let authored = workspace.area(Area::Authored).unwrap();
        let imported = workspace.area(Area::Imported).unwrap();
        workspace
            .unit(UnitKey::Course {
                course: course.clone(),
                chapter: "basics".into(),
                block: "hello".into(),
            })
            .unwrap();
        let mut observed = token(&workspace);
        let catalog = workspace.area(Area::Library).unwrap().join("catalog.json");
        let bytes = fs::read(&catalog).unwrap();
        for (index, (kind, key, path)) in [
            (RemovalKind::Project, &project, authored.join(&project)),
            (RemovalKind::Course, &course, authored.join(&course)),
            (RemovalKind::Course, &course, imported.join(&course)),
        ]
        .into_iter()
        .enumerate()
        {
            let original = path.with_file_name("saved-original");
            fs::rename(&path, &original).unwrap();
            #[cfg(unix)]
            std::os::unix::fs::symlink(&source, &path).unwrap();
            #[cfg(windows)]
            assert!(
                std::process::Command::new("cmd")
                    .args(["/C", "mklink", "/J"])
                    .arg(&path)
                    .arg(&source)
                    .status()
                    .unwrap()
                    .success()
            );
            assert!(
                workspace
                    .remove_learning(kind, key, &observed, false)
                    .is_err()
            );
            observed = token(&workspace); // first refresh sees invalid link/junction.
            assert!(
                workspace
                    .remove_learning(kind, key, &observed, false)
                    .is_err()
            );
            #[cfg(unix)]
            fs::remove_file(&path).unwrap();
            #[cfg(windows)]
            fs::remove_dir(&path).unwrap();
            if index != 0 {
                observed = token(&workspace); // also exercise refresh while absent.
            }
            copy_new(&source, &path).unwrap();
            fs::write(path.join("foreign"), "keep").unwrap();
            assert!(
                workspace
                    .remove_learning(kind, key, &observed, index != 0)
                    .is_err()
            );
            for _ in 0..2 {
                observed = token(&workspace);
                assert!(
                    workspace
                        .remove_learning(kind, key, &observed, false)
                        .is_err()
                );
                assert_eq!(fs::read_to_string(path.join("foreign")).unwrap(), "keep");
                assert_eq!(fs::read(&catalog).unwrap(), bytes);
            }
            fs::rename(&path, path.with_file_name(format!("foreign-{index}"))).unwrap();
            fs::rename(&original, &path).unwrap();
            observed = token(&workspace);
        }
        // Recovery of the same observed originals remains possible.
        workspace
            .remove_learning(RemovalKind::Course, &course, &observed, false)
            .unwrap();
        workspace
            .remove_learning(RemovalKind::Project, &project, &token(&workspace), false)
            .unwrap();
    }

    #[test]
    fn removal_first_invalid_observation_does_not_later_authorize_foreign_copy() {
        let (_dir, workspace, source) = fixture();
        let project = workspace
            .import_learning(source.clone(), false)
            .unwrap()
            .projects[0]
            .key
            .clone();
        let path = workspace.area(Area::Authored).unwrap().join(&project);
        let original = path.with_file_name("saved-original");
        fs::rename(&path, &original).unwrap();
        fs::write(&path, "invalid root").unwrap();
        let invalid = token(&workspace); // No previous trusted identity.
        assert!(
            workspace
                .remove_learning(RemovalKind::Project, &project, &invalid, false)
                .is_err()
        );
        fs::remove_file(&path).unwrap();
        copy_new(&source, &path).unwrap();
        fs::write(path.join("foreign"), "keep").unwrap();
        let observed = token(&workspace);
        assert!(
            workspace
                .remove_learning(RemovalKind::Project, &project, &observed, false)
                .is_err()
        );
        assert_eq!(fs::read_to_string(path.join("foreign")).unwrap(), "keep");
        assert!(original.join("course.json").exists());
        assert_eq!(workspace.library().unwrap().projects[0].key, project);
    }

    #[test]
    fn removal_rejects_previously_absent_optional_or_required_copy() {
        let (_dir, workspace, source) = fixture();
        let course = workspace
            .import_learning(source.clone(), true)
            .unwrap()
            .courses[0]
            .key
            .clone();
        let authored = workspace.area(Area::Authored).unwrap();
        let original = workspace.area(Area::Imported).unwrap().join(&course);
        let observed = token(&workspace);
        let unexpected = authored.join(&course);
        fs::create_dir(&unexpected).unwrap();
        fs::write(unexpected.join("foreign"), b"keep").unwrap();
        let unit = UnitKey::Course {
            course: course.clone(),
            chapter: "basics".into(),
            block: "hello".into(),
        };
        // Creating nested exercise files in an already existing foreign root
        // must not upgrade that root into trusted app-created data.
        workspace.unit(unit.clone()).unwrap();
        assert!(
            workspace
                .remove_learning(RemovalKind::Course, &course, &observed, false)
                .is_err()
        );
        assert_eq!(fs::read(unexpected.join("foreign")).unwrap(), b"keep");
        let refreshed = token(&workspace);
        assert!(
            workspace
                .remove_learning(RemovalKind::Course, &course, &refreshed, false)
                .is_err()
        );
        fs::rename(&unexpected, authored.join("foreign")).unwrap();
        // Opening now creates the course root itself, so its identity can be
        // legitimately adopted without silently authorizing the foreign tree.
        workspace.unit(unit).unwrap();
        let saved = original.with_file_name("saved-course");
        fs::rename(&original, &saved).unwrap();
        let missing = token(&workspace);
        copy_new(&source, &original).unwrap();
        assert!(
            workspace
                .remove_learning(RemovalKind::Course, &course, &missing, true)
                .is_err()
        );
        assert!(original.join("course.json").exists());
        assert!(saved.join("course.json").exists());
        assert_eq!(workspace.library().unwrap().courses[0].key, course);
        fs::rename(&original, original.with_file_name("foreign-course")).unwrap();
        fs::rename(&saved, &original).unwrap();
        workspace
            .remove_learning(RemovalKind::Course, &course, &token(&workspace), false)
            .unwrap();
        assert!(!unexpected.exists());
        assert_eq!(fs::read(authored.join("foreign/foreign")).unwrap(), b"keep");
        assert!(
            original
                .with_file_name("foreign-course")
                .join("course.json")
                .exists()
        );
    }

    #[test]
    fn removal_course_projects_and_builtin_are_isolated_and_reimportable() {
        let (_dir, workspace, source) = fixture();
        fn snapshot_bytes(path: &Path) -> Vec<(PathBuf, Option<Vec<u8>>)> {
            fn visit(root: &Path, path: &Path, rows: &mut Vec<(PathBuf, Option<Vec<u8>>)>) {
                if path.is_dir() {
                    rows.push((path.strip_prefix(root).unwrap().into(), None));
                    for child in fs::read_dir(path).unwrap() {
                        visit(root, &child.unwrap().path(), rows);
                    }
                } else {
                    rows.push((
                        path.strip_prefix(root).unwrap().into(),
                        Some(fs::read(path).unwrap()),
                    ));
                }
            }
            let mut rows = Vec::new();
            visit(path, path, &mut rows);
            rows.sort_by(|a, b| a.0.cmp(&b.0));
            rows
        }
        copy_new(
            &source.join("chapters/basics"),
            &source.join("chapters/advanced"),
        )
        .unwrap();
        let mut expanded = load_course(&source).unwrap();
        let mut second_chapter = expanded.chapters[0].clone();
        second_chapter.id = "advanced".into();
        for block in &mut second_chapter.blocks {
            match block {
                Block::Content { markdown, .. } => {
                    *markdown = markdown.replace("chapters/basics/", "chapters/advanced/")
                }
                Block::Program { directory, .. } => {
                    *directory = directory.replace("chapters/basics/", "chapters/advanced/")
                }
            }
        }
        expanded.chapters.push(second_chapter);
        fs::write(
            source.join("course.json"),
            serde_json::to_vec(&expanded).unwrap(),
        )
        .unwrap();
        let source_manifest = fs::read(source.join("course.json")).unwrap();
        let first = workspace
            .import_learning(source.clone(), true)
            .unwrap()
            .courses[0]
            .key
            .clone();
        let authored = workspace.area(Area::Authored).unwrap();
        let imported = workspace.area(Area::Imported).unwrap();
        let first_unit = workspace
            .unit(UnitKey::Course {
                course: first.clone(),
                chapter: "basics".into(),
                block: "hello".into(),
            })
            .unwrap();
        let file = first_unit.targets.primary.unwrap();
        let original = workspace.read_authored(&file).unwrap();
        workspace
            .save_authored(&file, "// student work", &original)
            .unwrap();
        workspace
            .unit(UnitKey::Course {
                course: first.clone(),
                chapter: "basics".into(),
                block: "sum".into(),
            })
            .unwrap();
        workspace
            .unit(UnitKey::Course {
                course: first.clone(),
                chapter: "advanced".into(),
                block: "hello".into(),
            })
            .unwrap();
        let mut revised: Course = serde_json::from_slice(&source_manifest).unwrap();
        revised.version = "other".into();
        fs::write(
            source.join("course.json"),
            serde_json::to_vec(&revised).unwrap(),
        )
        .unwrap();
        let second = workspace
            .import_learning(source.clone(), true)
            .unwrap()
            .courses[1]
            .key
            .clone();
        let project_source = source.join("chapters/basics/exercises/sum");
        let first_project = workspace
            .import_learning(project_source.clone(), false)
            .unwrap()
            .projects[0]
            .key
            .clone();
        let second_project = workspace
            .import_learning(project_source.clone(), false)
            .unwrap()
            .projects[1]
            .key
            .clone();
        let project_file = format!("{first_project}/main%2Ec");
        let before = workspace.read_authored(&project_file).unwrap();
        workspace
            .save_authored(&project_file, "// saved project", &before)
            .unwrap();
        workspace
            .save_project_targets(
                &UnitKey::Project {
                    project: first_project.clone(),
                },
                &Targets {
                    primary: Some(project_file.clone()),
                    ..Targets::default()
                },
            )
            .unwrap();
        let (id, version) = crate::bundled_course::builtin_identity().unwrap();
        revised.id = id;
        revised.version = version;
        fs::write(
            source.join("course.json"),
            serde_json::to_vec(&revised).unwrap(),
        )
        .unwrap();
        let builtin = workspace
            .import_learning(source.clone(), true)
            .unwrap()
            .courses[2]
            .key
            .clone();
        assert!(
            workspace
                .library_view(workspace.library().unwrap())
                .unwrap()
                .protected_courses
                .contains(&builtin)
        );
        assert!(
            workspace
                .remove_learning(RemovalKind::Course, &builtin, &token(&workspace), false)
                .is_err()
        );
        revised.version = "old".into();
        fs::write(
            source.join("course.json"),
            serde_json::to_vec(&revised).unwrap(),
        )
        .unwrap();
        let old = workspace
            .import_learning(source.clone(), true)
            .unwrap()
            .courses[3]
            .key
            .clone();
        assert!(
            workspace
                .remove_learning(RemovalKind::Course, &old, &token(&workspace), false)
                .unwrap()
                .warnings
                .is_empty()
        );
        let source_before = snapshot_bytes(&source);
        let result = workspace
            .remove_learning(RemovalKind::Course, &first, &token(&workspace), false)
            .unwrap();
        assert!(result.warnings.is_empty());
        assert!(!imported.join(&first).exists());
        assert!(!authored.join(&first).exists());
        assert!(imported.join(&second).exists());
        assert!(authored.join(&second_project).exists());
        assert!(
            workspace
                .remove_learning(
                    RemovalKind::Project,
                    &first_project,
                    &token(&workspace),
                    false
                )
                .unwrap()
                .warnings
                .is_empty()
        );
        assert!(!authored.join(&first_project).exists());
        assert!(
            workspace
                .library()
                .unwrap()
                .projects
                .iter()
                .all(|p| p.key != first_project)
        );
        assert_eq!(
            fs::read_to_string(project_source.join("main.c")).unwrap(),
            before
        );
        assert_eq!(snapshot_bytes(&source), source_before);
        fs::write(source.join("course.json"), source_manifest).unwrap();
        let mut new_course: Course =
            serde_json::from_slice(&fs::read(source.join("course.json")).unwrap()).unwrap();
        new_course.title.push_str(" revised");
        fs::write(
            source.join("course.json"),
            serde_json::to_vec(&new_course).unwrap(),
        )
        .unwrap();
        let new = workspace
            .import_learning(source.clone(), true)
            .unwrap()
            .courses
            .last()
            .unwrap()
            .key
            .clone();
        assert_ne!(new, first);
        assert_eq!(workspace.course(&new).unwrap().title, new_course.title);
        assert_eq!(
            workspace
                .read_authored(
                    workspace
                        .unit(UnitKey::Course {
                            course: new,
                            chapter: "basics".into(),
                            block: "hello".into()
                        })
                        .unwrap()
                        .targets
                        .primary
                        .as_deref()
                        .unwrap()
                )
                .unwrap(),
            original
        );
        let new = workspace
            .import_learning(project_source, false)
            .unwrap()
            .projects
            .last()
            .unwrap()
            .key
            .clone();
        assert_ne!(new, first_project);
        assert_eq!(
            workspace.read_authored(&format!("{new}/main%2Ec")).unwrap(),
            before
        );
        let mut reloaded = Workspace::load(
            workspace.config_file.clone(),
            workspace.default_workspace.clone(),
            workspace.default_temp.clone(),
        );
        let final_library = reloaded.library().unwrap();
        assert!(!final_library.courses.iter().any(|c| c.key == first));
        assert!(
            !final_library
                .projects
                .iter()
                .any(|p| p.key == first_project)
        );
        assert!(
            reloaded
                .remove_learning(RemovalKind::Project, &new, &token(&workspace), false)
                .is_err()
        );
        let saved_token = token(&reloaded);
        reloaded
            .apply(Preferences {
                workspace_root: Some(reloaded.default_workspace.with_file_name("other-workspace")),
                temp_root: Some(reloaded.default_temp.with_file_name("other-temp")),
            })
            .unwrap();
        assert!(reloaded.library().unwrap().projects.is_empty());
        reloaded.apply(Preferences::default()).unwrap();
        assert!(
            reloaded
                .library()
                .unwrap()
                .projects
                .iter()
                .any(|p| p.key == new)
        );
        assert!(
            reloaded
                .remove_learning(RemovalKind::Project, &new, &saved_token, false)
                .is_err()
        );
    }

    #[test]
    fn removal_faults_rollback_and_retained_locations_do_not_touch_reimport() {
        let (_dir, workspace, source) = fixture();
        let key = workspace
            .import_learning(source.clone(), true)
            .unwrap()
            .courses[0]
            .key
            .clone();
        workspace
            .unit(UnitKey::Course {
                course: key.clone(),
                chapter: "basics".into(),
                block: "hello".into(),
            })
            .unwrap();
        let imported = workspace.area(Area::Imported).unwrap();
        let authored = workspace.area(Area::Authored).unwrap();
        let catalog = workspace.area(Area::Library).unwrap().join("catalog.json");
        let before = fs::read(&catalog).unwrap();
        for fail_at in [0, 1] {
            let mut count = 0;
            let error = workspace
                .remove_with_operations(
                    RemovalKind::Course,
                    &key,
                    &token(&workspace),
                    false,
                    |workspace, tree| {
                        let now = count;
                        count += 1;
                        if now == fail_at {
                            return Err("synthetic rename error".into());
                        }
                        workspace.stage_removal(tree)
                    },
                    |_| panic!("catalog must not commit after staging failure"),
                )
                .err()
                .unwrap();
            assert!(error.contains("synthetic rename error"));
            assert_eq!(fs::read(&catalog).unwrap(), before);
            assert!(imported.join(&key).exists() && authored.join(&key).exists());
        }
        // Commit succeeds; first or second tree may be retained independently.
        let mut revised: Course =
            serde_json::from_slice(&fs::read(source.join("course.json")).unwrap()).unwrap();
        revised.version = "partial".into();
        fs::write(
            source.join("course.json"),
            serde_json::to_vec(&revised).unwrap(),
        )
        .unwrap();
        let partial = workspace
            .import_learning(source.clone(), true)
            .unwrap()
            .courses
            .last()
            .unwrap()
            .key
            .clone();
        workspace
            .unit(UnitKey::Course {
                course: partial.clone(),
                chapter: "basics".into(),
                block: "hello".into(),
            })
            .unwrap();
        let result = workspace
            .remove_with_commit(
                RemovalKind::Course,
                &partial,
                &token(&workspace),
                false,
                |library| {
                    workspace.save_library(library)?;
                    let stage = fs::read_dir(&authored)
                        .unwrap()
                        .map(|x| x.unwrap().path())
                        .find(|p| {
                            p.file_name()
                                .unwrap()
                                .to_string_lossy()
                                .starts_with(".codelearn-remove-")
                        })
                        .unwrap();
                    fs::write(stage.join("copy/retain.txt"), "preserve").unwrap();
                    Ok(())
                },
            )
            .unwrap();
        assert_eq!(result.warnings.len(), 1);
        assert!(!imported.join(&partial).exists());
        assert!(
            !workspace
                .library()
                .unwrap()
                .courses
                .iter()
                .any(|c| c.key == partial)
        );
        // Remove the deliberately retained staging from this private fixture to
        // keep subsequent synthetic controls independent (not product cleanup).
        let stage = fs::read_dir(&authored)
            .unwrap()
            .map(|x| x.unwrap().path())
            .find(|p| {
                p.file_name()
                    .unwrap()
                    .to_string_lossy()
                    .starts_with(".codelearn-remove-")
            })
            .unwrap();
        assert_eq!(
            fs::read_to_string(stage.join("copy/retain.txt")).unwrap(),
            "preserve"
        );
        let fresh_course = workspace
            .import_learning(source.clone(), true)
            .unwrap()
            .courses
            .last()
            .unwrap()
            .key
            .clone();
        assert_ne!(fresh_course, partial);
        assert!(imported.join(fresh_course).exists());
        assert_eq!(
            fs::read_to_string(stage.join("copy/retain.txt")).unwrap(),
            "preserve"
        );
        fs::remove_dir_all(stage).unwrap();
        let before = fs::read(&catalog).unwrap();
        let error = workspace
            .remove_with_commit(RemovalKind::Course, &key, &token(&workspace), false, |_| {
                Err("synthetic catalog write error".into())
            })
            .err()
            .unwrap();
        assert!(error.contains("synthetic catalog write error"));
        assert_eq!(fs::read(&catalog).unwrap(), before);
        assert!(imported.join(&key).exists() && authored.join(&key).exists());
        let error = workspace
            .remove_with_commit(RemovalKind::Course, &key, &token(&workspace), false, |_| {
                fs::create_dir(imported.join(&key)).unwrap();
                fs::write(imported.join(&key).join("competitor.txt"), "preserve").unwrap();
                Err("synthetic save error".into())
            })
            .err()
            .unwrap();
        assert!(
            error.starts_with("[codelearn:remove-rollback]")
                && error.contains("rollback failed")
                && error.contains(".codelearn-remove-")
        );
        assert_eq!(
            fs::read_to_string(imported.join(&key).join("competitor.txt")).unwrap(),
            "preserve"
        );
        assert!(authored.join(&key).exists());
        assert_eq!(fs::read(&catalog).unwrap(), before);
        let other_source = source.join("chapters/basics/exercises/sum");
        let project = workspace
            .import_learning(other_source.clone(), false)
            .unwrap()
            .projects[0]
            .key
            .clone();
        let result = workspace
            .remove_with_commit(
                RemovalKind::Project,
                &project,
                &token(&workspace),
                false,
                |library| {
                    workspace.save_library(library)?;
                    let stage = fs::read_dir(&authored)
                        .unwrap()
                        .map(|x| x.unwrap().path())
                        .find(|p| {
                            p.file_name()
                                .unwrap()
                                .to_string_lossy()
                                .starts_with(".codelearn-remove-")
                        })
                        .unwrap();
                    fs::write(stage.join("copy/new.txt"), "do not delete").unwrap();
                    Ok(())
                },
            )
            .unwrap();
        assert_eq!(result.warnings.len(), 1);
        assert!(
            !workspace
                .library()
                .unwrap()
                .projects
                .iter()
                .any(|p| p.key == project)
        );
        let fresh = workspace
            .import_learning(other_source, false)
            .unwrap()
            .projects
            .last()
            .unwrap()
            .key
            .clone();
        assert_ne!(fresh, project);
        assert!(authored.join(&fresh).exists());
        assert!(
            fs::read_dir(&authored)
                .unwrap()
                .filter_map(|entry| entry.ok())
                .any(|item| item.path().join("copy/new.txt").exists())
        );
    }

    #[test]
    fn removal_rejects_invalid_keys_catalog_and_replaced_roots() {
        let (_dir, workspace, source) = fixture();
        let key = workspace.import_learning(source, true).unwrap().courses[0]
            .key
            .clone();
        let catalog = workspace.area(Area::Library).unwrap().join("catalog.json");
        let original = fs::read(&catalog).unwrap();
        for invalid in [
            "",
            "../x",
            "/tmp/a",
            "Authored",
            "item-ABC",
            "item-../a",
            "item-ffff",
        ] {
            assert!(
                workspace
                    .remove_learning(RemovalKind::Course, invalid, &token(&workspace), false)
                    .is_err()
            );
        }
        assert!(
            workspace
                .remove_learning(RemovalKind::Project, &key, &token(&workspace), false)
                .is_err()
        );
        assert!(
            workspace
                .remove_learning(RemovalKind::Course, &key, "stale", false)
                .is_err()
        );
        fs::write(&catalog, "{").unwrap();
        assert!(
            workspace
                .remove_learning(RemovalKind::Course, &key, &token(&workspace), false)
                .is_err()
        );
        let mut duplicate: serde_json::Value = serde_json::from_slice(&original).unwrap();
        duplicate["projects"] =
            serde_json::json!([{"key":key,"title":"duplicate","targets":Targets::default()}]);
        fs::write(&catalog, serde_json::to_vec(&duplicate).unwrap()).unwrap();
        assert!(
            workspace
                .remove_learning(RemovalKind::Course, &key, &token(&workspace), false)
                .is_err()
        );
        fs::write(&catalog, &original).unwrap();
        let path = workspace.area(Area::Imported).unwrap();
        let moved = path.with_file_name("MovedImported");
        fs::rename(&path, &moved).unwrap();
        fs::create_dir(&path).unwrap();
        fs::create_dir(path.join(&key)).unwrap();
        fs::write(path.join(&key).join("sentinel"), "keep").unwrap();
        assert!(
            workspace
                .remove_learning(RemovalKind::Course, &key, &token(&workspace), false)
                .is_err()
        );
        assert!(moved.join(&key).exists());
        assert_eq!(
            fs::read_to_string(path.join(&key).join("sentinel")).unwrap(),
            "keep"
        );
        assert_eq!(fs::read(catalog).unwrap(), original);
    }

    #[test]
    fn removal_missing_copy_requires_confirmation_and_optional_student_copy_is_valid() {
        let (_dir, workspace, source) = fixture();
        let key = workspace
            .import_learning(source.clone(), true)
            .unwrap()
            .courses[0]
            .key
            .clone();
        assert!(!workspace.area(Area::Authored).unwrap().join(&key).exists());
        assert!(
            workspace
                .remove_learning(RemovalKind::Course, &key, &token(&workspace), false)
                .unwrap()
                .warnings
                .is_empty()
        );
        let key = workspace.import_learning(source, true).unwrap().courses[0]
            .key
            .clone();
        fs::rename(
            workspace.area(Area::Imported).unwrap().join(&key),
            workspace
                .area(Area::Imported)
                .unwrap()
                .join("missing-fixture"),
        )
        .unwrap();
        assert!(
            workspace
                .library_view(workspace.library().unwrap())
                .unwrap()
                .missing_copies
                .contains(&key)
        );
        assert!(
            workspace
                .remove_learning(RemovalKind::Course, &key, &token(&workspace), false)
                .is_err()
        );
        assert!(
            workspace
                .remove_learning(RemovalKind::Course, &key, &token(&workspace), true)
                .unwrap()
                .warnings
                .is_empty()
        );
        assert!(
            workspace
                .area(Area::Imported)
                .unwrap()
                .join("missing-fixture")
                .exists()
        );
        let source = workspace
            .area(Area::Imported)
            .unwrap()
            .join("missing-fixture");
        let project = workspace.import_learning(source, false).unwrap().projects[0]
            .key
            .clone();
        let authored = workspace.area(Area::Authored).unwrap();
        fs::rename(authored.join(&project), authored.join("missing-project")).unwrap();
        assert!(
            workspace
                .remove_learning(RemovalKind::Project, &project, &token(&workspace), false)
                .is_err()
        );
        fs::rename(authored.join("missing-project"), authored.join(&project)).unwrap();
        assert!(
            workspace
                .remove_learning(RemovalKind::Project, &project, &token(&workspace), true)
                .is_err()
        );
        fs::rename(authored.join(&project), authored.join("missing-project")).unwrap();
        assert!(
            workspace
                .remove_learning(RemovalKind::Project, &project, &token(&workspace), true)
                .unwrap()
                .warnings
                .is_empty()
        );
        assert!(authored.join("missing-project").exists());
    }

    #[cfg(unix)]
    #[test]
    fn removal_rejects_nested_links_special_files_and_changed_snapshots() {
        use std::os::unix::fs::symlink;
        let (_dir, workspace, source) = fixture();
        let project = workspace
            .import_learning(source.clone(), false)
            .unwrap()
            .projects[0]
            .key
            .clone();
        let path = workspace.area(Area::Authored).unwrap().join(&project);
        symlink(&source, path.join("linked")).unwrap();
        assert!(
            workspace
                .remove_learning(RemovalKind::Project, &project, &token(&workspace), false)
                .is_err()
        );
        assert!(source.join("course.json").exists());
        fs::remove_file(path.join("linked")).unwrap();
        let status = std::process::Command::new("mkfifo")
            .arg(path.join("pipe"))
            .status()
            .unwrap();
        assert!(status.success());
        assert!(
            workspace
                .remove_learning(RemovalKind::Project, &project, &token(&workspace), false)
                .is_err()
        );
        fs::remove_file(path.join("pipe")).unwrap();
        // A non-privileged process cannot stage a removal in a readonly area.
        use std::os::unix::fs::PermissionsExt;
        let area = path.parent().unwrap();
        let perms = fs::metadata(area).unwrap().permissions();
        fs::set_permissions(area, fs::Permissions::from_mode(0o555)).unwrap();
        let writable = match tempfile::NamedTempFile::new_in(area) {
            Ok(file) => {
                drop(file);
                true
            }
            Err(_) => false,
        };
        if !writable {
            assert!(
                workspace
                    .remove_learning(RemovalKind::Project, &project, &token(&workspace), false)
                    .is_err()
            );
            assert!(path.exists());
        }
        fs::set_permissions(area, perms).unwrap();
        let snapshot = capture_tree(&path).unwrap();
        fs::rename(&path, path.with_file_name("old-copy")).unwrap();
        fs::create_dir(&path).unwrap();
        fs::write(path.join("sentinel"), "keep").unwrap();
        assert!(verify_tree(&path, &snapshot).is_err());
        assert_eq!(fs::read_to_string(path.join("sentinel")).unwrap(), "keep");
        fs::remove_file(path.join("sentinel")).unwrap();
        fs::remove_dir(&path).unwrap();
        fs::rename(path.with_file_name("old-copy"), &path).unwrap();
        let error = workspace
            .remove_with_operations(
                RemovalKind::Project,
                &project,
                &token(&workspace),
                false,
                |workspace, tree| {
                    fs::rename(
                        &tree.original,
                        tree.original.with_file_name("replaced-copy"),
                    )
                    .unwrap();
                    fs::create_dir(&tree.original).unwrap();
                    fs::write(tree.original.join("foreign"), "keep").unwrap();
                    workspace.stage_removal(tree)
                },
                |_| panic!("identity mismatch must not commit"),
            )
            .err()
            .unwrap();
        assert!(error.contains("changed"));
        assert_eq!(fs::read_to_string(path.join("foreign")).unwrap(), "keep");
        assert!(path.with_file_name("replaced-copy").exists());
    }

    #[cfg(windows)]
    #[test]
    fn removal_rejects_junctions_at_target_and_inside_target() {
        let (_dir, workspace, source) = fixture();
        let project = workspace
            .import_learning(source.clone(), false)
            .unwrap()
            .projects[0]
            .key
            .clone();
        let path = workspace.area(Area::Authored).unwrap().join(&project);
        let junction = path.join("junction");
        let link = |destination: &Path| {
            assert!(
                std::process::Command::new("cmd")
                    .args(["/C", "mklink", "/J"])
                    .arg(destination)
                    .arg(&source)
                    .status()
                    .unwrap()
                    .success()
            );
        };
        link(&junction);
        assert!(
            workspace
                .remove_learning(RemovalKind::Project, &project, &token(&workspace), false)
                .is_err()
        );
        fs::remove_dir(junction).unwrap();
        fs::rename(&path, path.with_file_name("saved-copy")).unwrap();
        link(&path);
        assert!(
            workspace
                .remove_learning(RemovalKind::Project, &project, &token(&workspace), false)
                .is_err()
        );
        assert!(source.join("course.json").exists());
        fs::remove_dir(path).unwrap();
    }

    #[test]
    fn course_versions_student_copies_reset_and_project_metadata() {
        let (_directory, workspace, source) = fixture();
        let library = workspace.import_learning(source.clone(), true).unwrap();
        let first = library.courses[0].key.clone();
        let course = workspace.course(&first).unwrap();
        assert!(matches!(
            &course.chapters[0].blocks[..],
            [
                Block::Content { .. },
                Block::Program { .. },
                Block::Content { .. },
                Block::Program { .. }
            ]
        ));
        assert!(
            matches!(workspace.import_learning(source.clone(), true), Err(error) if error.starts_with("[codelearn:course-duplicate]"))
        );
        let mut next = course.clone();
        next.version = "1.1".into();
        fs::write(
            source.join("course.json"),
            serde_json::to_vec(&next).unwrap(),
        )
        .unwrap();
        let library = workspace.import_learning(source.clone(), true).unwrap();
        let key = |course: &str, block: &str| UnitKey::Course {
            course: course.into(),
            chapter: "basics".into(),
            block: block.into(),
        };
        let a = workspace.unit(key(&first, "hello")).unwrap();
        let b = workspace.unit(key(&first, "sum")).unwrap();
        let newer = workspace
            .unit(key(&library.courses[1].key, "hello"))
            .unwrap();
        let path = a.targets.primary.as_ref().unwrap();
        let original = workspace.read_authored(path).unwrap();
        workspace
            .save_authored(path, "// saved student work\n", &original)
            .unwrap();
        assert_eq!(
            workspace
                .read_authored(
                    workspace
                        .unit(a.key.clone())
                        .unwrap()
                        .targets
                        .primary
                        .as_ref()
                        .unwrap()
                )
                .unwrap(),
            "// saved student work\n"
        );
        assert_eq!(
            workspace
                .read_authored(newer.targets.primary.as_ref().unwrap())
                .unwrap(),
            original
        );
        assert_eq!(
            fs::read_to_string(
                workspace
                    .area(Area::Imported)
                    .unwrap()
                    .join(&first)
                    .join("chapters/basics/exercises/hello/main.c")
            )
            .unwrap(),
            original
        );
        let catalog = workspace.area(Area::Library).unwrap().join("catalog.json");
        let catalog_before = fs::read(&catalog).unwrap();
        let text_path = source.join("chapters/basics/welcome.md");
        let text_before = fs::read(&text_path).unwrap();
        next.version = "1.2".into();
        fs::write(
            source.join("course.json"),
            serde_json::to_vec(&next).unwrap(),
        )
        .unwrap();
        fs::write(&text_path, "![Missing](images/missing.png)").unwrap();
        assert!(workspace.import_learning(source.clone(), true).is_err());
        assert_eq!(fs::read(catalog).unwrap(), catalog_before);
        assert_eq!(
            workspace.read_authored(path).unwrap(),
            "// saved student work\n"
        );
        for entry in &library.courses {
            assert_eq!(
                fs::read(
                    workspace
                        .area(Area::Imported)
                        .unwrap()
                        .join(&entry.key)
                        .join("chapters/basics/welcome.md")
                )
                .unwrap(),
                text_before
            );
        }
        fs::write(text_path, text_before).unwrap();
        let extra = workspace
            .authored_path(&a.root, true)
            .unwrap()
            .join("extra.txt");
        fs::write(&extra, "keep").unwrap();
        let b_before = workspace
            .read_authored(b.targets.primary.as_ref().unwrap())
            .unwrap();
        workspace.reset_exercise(&a.key).unwrap();
        assert_eq!(workspace.read_authored(path).unwrap(), original);
        assert_eq!(fs::read_to_string(extra).unwrap(), "keep");
        assert_eq!(
            workspace
                .read_authored(b.targets.primary.as_ref().unwrap())
                .unwrap(),
            b_before
        );
        assert!(
            workspace
                .content(&first, "basics", "welcome")
                .unwrap()
                .contains("Values")
        );
        assert!(
            workspace
                .image(&first, "basics", "welcome", "images/steps.png")
                .unwrap()
                .starts_with(b"\x89PNG")
        );
        for reference in [
            "../../../outside.png",
            "https://example.com/image.png",
            "file:///etc/passwd",
            "%2e%2e/%2e%2e/%2e%2e/outside.png",
            "exercises/hello/main.c",
        ] {
            assert!(
                workspace
                    .image(&first, "basics", "welcome", reference)
                    .is_err()
            );
        }
        let project_source = source.join("chapters/basics/exercises/sum");
        let library = workspace
            .import_learning(project_source.clone(), false)
            .unwrap();
        let project = workspace
            .unit(UnitKey::Project {
                project: library.projects[0].key.clone(),
            })
            .unwrap();
        let targets = Targets {
            primary: Some(joined(&project.root, "main.c").unwrap()),
            additional: vec![joined(&project.root, "sum.c").unwrap()],
            includes: vec![project.root.clone()],
        };
        workspace
            .save_project_targets(&project.key, &targets)
            .unwrap();
        assert!(workspace.unit(project.key).unwrap().targets == targets);
        assert!(!project_source.join(".codelearn-project.json").exists());
        assert!(
            !workspace
                .authored_path(&project.root, true)
                .unwrap()
                .join(".codelearn-project.json")
                .exists()
        );
    }

    #[test]
    fn invalid_courses_and_linked_sources_never_register() {
        let (_directory, workspace, source) = fixture();
        let manifest = fs::read(source.join("course.json")).unwrap();
        let original: serde_json::Value = serde_json::from_slice(&manifest).unwrap();
        for invalid in ["{", "{}"] {
            fs::write(source.join("course.json"), invalid).unwrap();
            assert!(workspace.import_learning(source.clone(), true).is_err());
        }
        for value in [
            "../outside.md",
            "chapters/missing.md",
            "C:/outside.md",
            "chapters\\outside.md",
        ] {
            let mut invalid = original.clone();
            invalid["chapters"][0]["blocks"][0]["markdown"] = value.into();
            fs::write(
                source.join("course.json"),
                serde_json::to_vec(&invalid).unwrap(),
            )
            .unwrap();
            assert!(workspace.import_learning(source.clone(), true).is_err());
        }
        let mut invalid = original.clone();
        invalid["chapters"][0]["blocks"][1]["targets"]["primary"] = "../sum/main.c".into();
        fs::write(
            source.join("course.json"),
            serde_json::to_vec(&invalid).unwrap(),
        )
        .unwrap();
        assert!(workspace.import_learning(source.clone(), true).is_err());
        fs::write(source.join("course.json"), &manifest).unwrap();
        let markdown = "chapters/basics/welcome.md";
        let text_path = source.join(markdown);
        let original_text = fs::read(&text_path).unwrap();
        let valid_images = concat!(
            "![Inline](images/steps.png)\n",
            "![Full reference][figure]\n![Collapsed][]\n![Shortcut]\n",
            "\n[FIGURE]: images/steps.png \"Figure title\"\n",
            "[Collapsed]: <images/steps.png>\n[Shortcut]: images/steps.png\n",
            "![Encoded](images/%73teps.png)\n",
            "![Parent](../basics/images/steps.png)\n",
            "`![Code](missing-code.png)`\n\n```md\n![Code](missing-fenced.png)\n```\n",
            "\n<!-- ![Comment](missing-comment.png) -->\n",
            "<img src=\"missing-html.png\">\n",
            "![Undefined][not-defined]\n"
        );
        fs::write(source.join("chapters/basics/images/vector.svg"), "<svg/>").unwrap();
        fs::write(&text_path, valid_images).unwrap();
        assert!(load_course(&source).is_ok());
        for text in [
            "![Missing](images/missing.png)",
            "![Missing][figure]\n\n[figure]: images/missing.png",
            "![Missing][]\n\n[Missing]: images/missing.png",
            "![Missing]\n\n[Missing]: images/missing.png",
            "![Outside](../../../outside.png)",
            "![Outside](%2e%2e/%2e%2e/%2e%2e/outside.png)",
            "![Absolute](/outside.png)",
            "![Remote](https://example.com/image.png)",
            "![File](file:///outside.png)",
            "![Source](exercises/hello/main.c)",
            "![Vector](images/vector.svg)",
        ] {
            fs::write(&text_path, text).unwrap();
            let error = workspace
                .import_learning(source.clone(), true)
                .err()
                .unwrap();
            assert!(error.contains(markdown), "{error}");
            assert!(error.contains("image"), "{error}");
            assert!(workspace.library().unwrap().courses.is_empty());
            assert!(
                fs::read_dir(workspace.area(Area::Imported).unwrap())
                    .unwrap()
                    .next()
                    .is_none()
            );
        }
        fs::write(&text_path, original_text).unwrap();
        let alias = "chapters/alias.md";
        fs::hard_link(source.join(markdown), source.join(alias)).unwrap();
        let duplicate_paths = [
            markdown,
            alias,
            #[cfg(windows)]
            "chapters/BASICS/WELCOME.md",
        ];
        for path in duplicate_paths {
            let mut invalid = original.clone();
            invalid["chapters"][0]["blocks"][2]["markdown"] = path.into();
            fs::write(
                source.join("course.json"),
                serde_json::to_vec(&invalid).unwrap(),
            )
            .unwrap();
            let error = workspace
                .import_learning(source.clone(), true)
                .err()
                .unwrap();
            assert!(error.contains("separate Markdown files"), "{error}");
        }
        let mut cross_chapter = original.clone();
        cross_chapter["chapters"]
            .as_array_mut()
            .unwrap()
            .push(serde_json::json!({
                "id": "other", "title": "Other", "blocks": [
                    {"kind": "content", "id": "reading", "markdown": markdown}
                ]
            }));
        fs::write(
            source.join("course.json"),
            serde_json::to_vec(&cross_chapter).unwrap(),
        )
        .unwrap();
        assert!(
            workspace
                .import_learning(source.clone(), true)
                .err()
                .unwrap()
                .contains("separate Markdown files")
        );
        fs::create_dir(source.join("other")).unwrap();
        fs::write(source.join("other/welcome.md"), "Independent reading").unwrap();
        cross_chapter["chapters"][1]["blocks"][0]["markdown"] = "other/welcome.md".into();
        fs::write(
            source.join("course.json"),
            serde_json::to_vec(&cross_chapter).unwrap(),
        )
        .unwrap();
        assert!(load_course(&source).is_ok());
        fs::write(source.join("course.json"), manifest).unwrap();
        let outside = source.parent().unwrap().join("outside");
        fs::create_dir(&outside).unwrap();
        #[cfg(unix)]
        std::os::unix::fs::symlink(&outside, source.join("linked")).unwrap();
        #[cfg(windows)]
        assert!(
            std::process::Command::new("cmd")
                .args(["/c", "mklink", "/J"])
                .arg(source.join("linked"))
                .arg(&outside)
                .output()
                .unwrap()
                .status
                .success()
        );
        fs::write(outside.join("outside.png"), b"\x89PNG\r\n\x1a\n").unwrap();
        fs::write(&text_path, "![Linked](../../linked/outside.png)").unwrap();
        let error = workspace.import_learning(source, true).err().unwrap();
        assert!(error.contains("Invalid image"), "{error}");
        assert!(error.contains(markdown), "{error}");
        assert!(workspace.library().unwrap().courses.is_empty());
    }
}
