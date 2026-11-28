//! Fast SIMD-accelerated path normalization matching `pathspec.util.normalize_file`.

use std::borrow::Cow;

use crate::simd;

/// Normalize a file path to POSIX separators, collapsing `//` and `/./`,
/// and stripping leading `./` and `/`.
pub fn normalize_file<'a>(file: &'a str, separators: &[&str]) -> Cow<'a, str> {
    let mut s: Cow<'a, str> = Cow::Borrowed(file);

    // 1. Replace custom separators with '/'.
    for &sep in separators {
        if !sep.is_empty() && sep != "/" {
            if sep.len() == 1 {
                let b = sep.as_bytes()[0];
                if simd::find_byte(s.as_bytes(), b).is_some() {
                    s = Cow::Owned(s.replace(sep, "/"));
                }
            } else if s.contains(sep) {
                s = Cow::Owned(s.replace(sep, "/"));
            }
        }
    }

    // 2. Collapse interior `/(?:/|\./)+` -> `/`.
    let bytes = s.as_bytes();
    if needs_interior_collapse(bytes) {
        s = Cow::Owned(collapse_interior(&s));
    }

    // 3. Strip leading `./` repeatedly and a single leading `/`.
    match s {
        Cow::Borrowed(b) => Cow::Borrowed(strip_leading_prefixes(b)),
        Cow::Owned(o) => {
            let trimmed = strip_leading_prefixes(&o);
            if trimmed.len() == o.len() {
                Cow::Owned(o)
            } else {
                Cow::Owned(trimmed.to_owned())
            }
        }
    }
}

#[inline]
fn needs_interior_collapse(bytes: &[u8]) -> bool {
    let mut pos = 0;
    while let Some(idx) = simd::find_byte(&bytes[pos..], b'/') {
        let i = pos + idx;
        if i + 1 < bytes.len() {
            let next = bytes[i + 1];
            if next == b'/' {
                return true;
            }
            if next == b'.' && i + 2 < bytes.len() && bytes[i + 2] == b'/' {
                return true;
            }
        }
        pos = i + 1;
    }
    false
}

fn collapse_interior(s: &str) -> String {
    let bytes = s.as_bytes();
    let mut out = String::with_capacity(s.len());
    let mut i = 0;
    while i < bytes.len() {
        if bytes[i] == b'/' {
            out.push('/');
            i += 1;
            loop {
                if i < bytes.len() && bytes[i] == b'/' {
                    i += 1;
                } else if i + 1 < bytes.len() && bytes[i] == b'.' && bytes[i + 1] == b'/' {
                    i += 2;
                } else {
                    break;
                }
            }
        } else {
            // Advance to next '/' or end.
            let next = simd::find_byte(&bytes[i..], b'/')
                .map(|off| i + off)
                .unwrap_or(bytes.len());
            out.push_str(&s[i..next]);
            i = next;
        }
    }
    out
}

#[inline]
fn strip_leading_prefixes(mut s: &str) -> &str {
    while let Some(rest) = s.strip_prefix("./") {
        s = rest;
    }
    if let Some(rest) = s.strip_prefix('/') {
        s = rest;
    }
    s
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_normalize_basic() {
        assert_eq!(normalize_file("a/b/c", &[]), "a/b/c");
        assert_eq!(normalize_file("./a/b", &[]), "a/b");
        assert_eq!(normalize_file("././a/b", &[]), "a/b");
        assert_eq!(normalize_file("/a/b", &[]), "a/b");
        assert_eq!(normalize_file("///a//b/./c", &[]), "a/b/c");
        assert_eq!(normalize_file("/./a/././b/", &[]), "a/b/");
        assert_eq!(normalize_file("a\\b\\c", &["\\"]), "a/b/c");
        assert_eq!(normalize_file("a/.", &[]), "a/.");
    }
}
