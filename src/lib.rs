//! Fast gitignore-style file path pattern matching for Python (`cp39-abi3`, `gil_used = false`).

mod gitignore;
mod normalize;
mod simd;

use pyo3::exceptions::{PyTypeError, PyUnicodeDecodeError, PyValueError};
use pyo3::prelude::*;
use pyo3::types::{PyByteArray, PyBytes, PyString};

use crate::gitignore::{CompiledPattern, ErrorMode, GitIgnoreEngine};

pyo3::create_exception!(_ppathspec, GitIgnorePatternError, PyValueError);

fn parse_error_mode(errors: Option<&str>) -> PyResult<ErrorMode> {
    match errors {
        None | Some("null") => Ok(ErrorMode::Null),
        Some("literal") => Ok(ErrorMode::Literal),
        Some("raise") => Ok(ErrorMode::Raise),
        Some(other) => Err(PyValueError::new_err(format!(
            "errors={other:?} is not a valid value."
        ))),
    }
}

/// Extract a UTF-8 `&str` or `String` from `str | bytes | bytearray`.
fn extract_str_or_bytes(obj: &Bound<'_, PyAny>) -> PyResult<String> {
    if let Ok(s) = obj.cast::<PyString>() {
        return Ok(s.to_cow()?.into_owned());
    }
    if let Ok(b) = obj.cast::<PyBytes>() {
        let slice = b.as_bytes();
        return std::str::from_utf8(slice)
            .map(ToOwned::to_owned)
            .map_err(|e| {
                PyUnicodeDecodeError::new_err((
                    "utf-8",
                    slice.to_vec(),
                    e.valid_up_to(),
                    e.valid_up_to() + 1,
                    "invalid utf-8",
                ))
            });
    }
    if let Ok(ba) = obj.cast::<PyByteArray>() {
        // SAFETY: We copy/validate immediately while holding the GIL.
        let slice = unsafe { ba.as_bytes() };
        return std::str::from_utf8(slice)
            .map(ToOwned::to_owned)
            .map_err(|e| {
                PyUnicodeDecodeError::new_err((
                    "utf-8",
                    slice.to_vec(),
                    e.valid_up_to(),
                    e.valid_up_to() + 1,
                    "invalid utf-8",
                ))
            });
    }
    Err(PyTypeError::new_err("expected str, bytes, or bytearray"))
}

#[pyfunction]
#[pyo3(signature = (file, separators=None))]
fn normalize_file_rs(file: &Bound<'_, PyAny>, separators: Option<Vec<String>>) -> PyResult<String> {
    let s = extract_str_or_bytes(file)?;
    let sep_refs: Vec<&str> = match &separators {
        Some(v) => v.iter().map(String::as_str).collect(),
        None => Vec::new(),
    };
    Ok(normalize::normalize_file(&s, &sep_refs).into_owned())
}

#[pyfunction]
#[pyo3(signature = (pattern, errors=None))]
fn validate_gitignore_pattern(pattern: &str, errors: Option<&str>) -> PyResult<Option<bool>> {
    let mode = parse_error_mode(errors)?;
    CompiledPattern::compile(pattern, mode)
        .map(|p| p.include)
        .map_err(|_| GitIgnorePatternError::new_err(format!("Invalid git pattern: {pattern:?}")))
}

#[pyclass(frozen)]
pub struct GitIgnoreMatcher {
    engine: GitIgnoreEngine,
    pattern_count: usize,
}

#[pymethods]
impl GitIgnoreMatcher {
    #[new]
    #[pyo3(signature = (lines, errors=None))]
    fn new(lines: Vec<String>, errors: Option<&str>) -> PyResult<Self> {
        let mode = parse_error_mode(errors)?;
        let pattern_count = lines.len();
        let engine = GitIgnoreEngine::from_lines(lines.iter().map(String::as_str), mode)
            .map_err(|_| GitIgnorePatternError::new_err("Invalid gitignore pattern"))?;
        Ok(Self {
            engine,
            pattern_count,
        })
    }

    fn match_normalized(&self, norm_file: &str) -> (Option<bool>, Option<usize>) {
        self.engine.match_file(norm_file)
    }

    #[pyo3(signature = (file, separators=None))]
    fn match_file(
        &self,
        file: &Bound<'_, PyAny>,
        separators: Option<Vec<String>>,
    ) -> PyResult<bool> {
        let s = extract_str_or_bytes(file)?;
        let sep_refs: Vec<&str> = match &separators {
            Some(v) => v.iter().map(String::as_str).collect(),
            None => Vec::new(),
        };
        let norm = normalize::normalize_file(&s, &sep_refs);
        Ok(self.engine.match_file(&norm).0.unwrap_or(false))
    }

    #[pyo3(signature = (file, separators=None))]
    fn check_file(
        &self,
        file: &Bound<'_, PyAny>,
        separators: Option<Vec<String>>,
    ) -> PyResult<(Option<bool>, Option<usize>)> {
        let s = extract_str_or_bytes(file)?;
        let sep_refs: Vec<&str> = match &separators {
            Some(v) => v.iter().map(String::as_str).collect(),
            None => Vec::new(),
        };
        let norm = normalize::normalize_file(&s, &sep_refs);
        Ok(self.engine.match_file(&norm))
    }

    #[pyo3(signature = (files, separators=None, negate=false))]
    fn match_files_list(
        &self,
        files: Vec<String>,
        separators: Option<Vec<String>>,
        negate: bool,
    ) -> Vec<String> {
        let sep_refs: Vec<&str> = match &separators {
            Some(v) => v.iter().map(String::as_str).collect(),
            None => Vec::new(),
        };
        let mut out = Vec::new();
        for f in files {
            let norm = normalize::normalize_file(&f, &sep_refs);
            let mut inc = self.engine.match_file(&norm).0.unwrap_or(false);
            if negate {
                inc = !inc;
            }
            if inc {
                out.push(f);
            }
        }
        out
    }

    fn __len__(&self) -> usize {
        self.pattern_count
    }
}

#[pymodule(gil_used = false)]
fn _ppathspec(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add(
        "GitIgnorePatternError",
        m.py().get_type::<GitIgnorePatternError>(),
    )?;
    m.add_class::<GitIgnoreMatcher>()?;
    m.add_function(wrap_pyfunction!(normalize_file_rs, m)?)?;
    m.add_function(wrap_pyfunction!(validate_gitignore_pattern, m)?)?;
    Ok(())
}
