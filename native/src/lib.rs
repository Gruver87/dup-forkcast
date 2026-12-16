//! Forkcast native accelerator: tree walk, glob match, parallel text search.
use pyo3::prelude::*;
use pyo3::types::{PyDict, PyList};
use rayon::prelude::*;
use regex::Regex;
use sha1::{Digest, Sha1};
use std::collections::{BTreeMap, BTreeSet, HashSet};
use std::fs;
use std::path::{Path, PathBuf};
use walkdir::WalkDir;

const TEXT_EXT: &[&str] = &[
    "py", "pyi", "js", "ts", "tsx", "go", "rs", "java", "md", "toml", "json",
];

fn normalize(path: &str) -> String {
    let mut p = path.replace('\\', "/");
    while p.starts_with("./") {
        p = p[2..].to_string();
    }
    p
}

fn translate_glob(pattern: &str) -> String {
    let mut out = String::new();
    let bytes = pattern.as_bytes();
    let mut i = 0;
    while i < bytes.len() {
        let ch = bytes[i] as char;
        if ch == '*' {
            if i + 1 < bytes.len() && bytes[i + 1] as char == '*' {
                i += 2;
                if i < bytes.len() && bytes[i] as char == '/' {
                    out.push_str("(?:.*/)?");
                    i += 1;
                } else {
                    out.push_str(".*");
                }
            } else {
                out.push_str("[^/]*");
                i += 1;
            }
        } else if ch == '?' {
            out.push_str("[^/]");
            i += 1;
        } else {
            // regex escape
            match ch {
                '.' | '+' | '(' | ')' | '|' | '^' | '$' | '{' | '}' | '[' | ']' | '\\' => {
                    out.push('\\');
                    out.push(ch);
                }
                _ => out.push(ch),
            }
            i += 1;
        }
    }
    out
}

fn compile_glob(pattern: &str) -> Regex {
    let pat = normalize(pattern);
    let re = format!("^{}$", translate_glob(&pat));
    Regex::new(&re).unwrap_or_else(|_| Regex::new("^$").unwrap())
}

fn glob_match(path: &str, pattern: &str) -> bool {
    let p = normalize(path);
    let pat = normalize(pattern);
    if compile_glob(&pat).is_match(&p) {
        return true;
    }
    // prefix match for literal patterns without wildcards
    if !pat.contains('*') && !pat.contains('?') && !pat.contains('[') {
        let base = pat.trim_end_matches('/');
        return p == base || p.starts_with(&(base.to_string() + "/"));
    }
    false
}

fn any_match(path: &str, patterns: &[String]) -> bool {
    patterns.iter().any(|pat| glob_match(path, pat))
}

fn is_text_ext(path: &Path) -> bool {
    path.extension()
        .and_then(|e| e.to_str())
        .map(|e| TEXT_EXT.iter().any(|x| x.eq_ignore_ascii_case(e)))
        .unwrap_or(false)
}

#[pyfunction]
fn match_glob(path: &str, pattern: &str) -> bool {
    glob_match(path, pattern)
}

#[pyfunction]
fn paths_matching(paths: Vec<String>, patterns: Vec<String>) -> Vec<String> {
    let mut out: Vec<String> = paths
        .into_iter()
        .filter(|p| any_match(p, &patterns))
        .collect();
    out.sort();
    out
}

#[pyfunction]
#[pyo3(signature = (root, ignore=None, max_bytes=1_500_000, with_texts=false))]
fn scan_tree(
    py: Python<'_>,
    root: &str,
    ignore: Option<Vec<String>>,
    max_bytes: u64,
    with_texts: bool,
) -> PyResult<PyObject> {
    let root_path = PathBuf::from(root);
    let mut ignore_dirs: HashSet<String> = [
        ".git",
        ".forkcast",
        "__pycache__",
        ".venv",
        "venv",
        "node_modules",
        "dist",
        "build",
        ".mypy_cache",
        ".pytest_cache",
    ]
    .into_iter()
    .map(str::to_string)
    .collect();
    if let Some(extra) = ignore {
        ignore_dirs.extend(extra);
    }

    let mut files: Vec<(String, PathBuf)> = Vec::new();
    for entry in WalkDir::new(&root_path)
        .into_iter()
        .filter_entry(|e| {
            if e.file_type().is_dir() {
                let name = e.file_name().to_string_lossy();
                if ignore_dirs.contains(name.as_ref()) || name.ends_with(".egg-info") {
                    return false;
                }
            }
            true
        })
        .filter_map(|e| e.ok())
    {
        if !entry.file_type().is_file() {
            continue;
        }
        let path = entry.path();
        if !is_text_ext(path) {
            continue;
        }
        let meta = match entry.metadata() {
            Ok(m) => m,
            Err(_) => continue,
        };
        if meta.len() > max_bytes {
            continue;
        }
        let rel = match path.strip_prefix(&root_path) {
            Ok(r) => normalize(&r.to_string_lossy()),
            Err(_) => continue,
        };
        files.push((rel, path.to_path_buf()));
    }
    files.sort_by(|a, b| a.0.cmp(&b.0));

    let scanned: Vec<(String, String, String)> = files
        .par_iter()
        .filter_map(|(rel, path)| {
            let bytes = fs::read(path).ok()?;
            if bytes.contains(&0) {
                return None;
            }
            let text = String::from_utf8_lossy(&bytes).into_owned();
            let mut hasher = Sha1::new();
            hasher.update(text.as_bytes());
            let digest = format!("{:x}", hasher.finalize());
            Some((rel.clone(), text, digest[..12].to_string()))
        })
        .collect();

    let mut paths = BTreeSet::new();
    let mut hashes = BTreeMap::new();
    let mut texts = BTreeMap::new();
    let mut loc: usize = 0;
    for (rel, text, digest) in scanned {
        loc += text.bytes().filter(|b| *b == b'\n').count() + 1;
        paths.insert(rel.clone());
        hashes.insert(rel.clone(), digest);
        if with_texts {
            texts.insert(rel, text);
        }
    }

    let dict = PyDict::new(py);
    dict.set_item("root", normalize(root))?;
    dict.set_item("paths", PyList::new(py, paths.iter().map(|s| s.as_str()))?)?;
    dict.set_item("hashes", hashes)?;
    if with_texts {
        dict.set_item("files", texts)?;
    } else {
        dict.set_item("files", PyDict::new(py))?;
    }
    let stats = PyDict::new(py);
    stats.set_item("files", paths.len())?;
    stats.set_item("loc", loc)?;
    dict.set_item("stats", stats)?;
    dict.set_item("engine", "rust")?;
    Ok(dict.into())
}

#[pyfunction]
fn text_search(
    files: BTreeMap<String, String>,
    scope: Vec<String>,
    pattern: &str,
    limit: usize,
) -> PyResult<Vec<(String, usize)>> {
    let rx = Regex::new(pattern).map_err(|e| {
        pyo3::exceptions::PyValueError::new_err(format!("invalid regex: {e}"))
    })?;
    let scoped: Vec<(String, String)> = files
        .into_iter()
        .filter(|(path, _)| any_match(path, &scope))
        .collect();

    let mut hits: Vec<(String, usize)> = scoped
        .par_iter()
        .flat_map(|(path, text)| {
            rx.find_iter(text)
                .map(|m| {
                    let lineno = text.as_bytes()[..m.start()]
                        .iter()
                        .filter(|b| **b == b'\n')
                        .count()
                        + 1;
                    (path.clone(), lineno)
                })
                .collect::<Vec<_>>()
        })
        .collect();
    hits.sort();
    if hits.len() > limit {
        hits.truncate(limit);
    }
    Ok(hits)
}

#[pymodule]
fn forkcast_native(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(match_glob, m)?)?;
    m.add_function(wrap_pyfunction!(paths_matching, m)?)?;
    m.add_function(wrap_pyfunction!(scan_tree, m)?)?;
    m.add_function(wrap_pyfunction!(text_search, m)?)?;
    m.add("__version__", "0.1.4")?;
    Ok(())
}
