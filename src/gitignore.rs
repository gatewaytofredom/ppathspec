//! Pure-Rust gitignore pattern compiler and matcher with exact `pathspec.GitIgnoreSpec` semantics.

use crate::simd;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ErrorMode {
    Null,
    Literal,
    Raise,
}

#[derive(Debug, Clone)]
pub enum GlobToken {
    Literal(char),
    AnyChar,
    Star,
    CharClass {
        negated: bool,
        chars: Vec<char>,
        ranges: Vec<(char, char)>,
    },
}

#[derive(Debug, Clone)]
pub enum SegmentMatcher {
    Literal(String),
    WildcardAll,
    PrefixLiteral(String),
    SuffixLiteral(String),
    Glob(Vec<GlobToken>),
    GlobStar,
    DoubleStarBackslash,
}

#[derive(Debug, Clone)]
pub enum PatternKind {
    /// `**` or `*`: matches every path; `ps_d` only at trailing `/`.
    MatchAll,
    /// `**/` or `*/`: matches any directory (any `/` in path).
    MatchAllDirs,
    /// General segment-based pattern.
    Segments {
        segments: Vec<SegmentMatcher>,
        is_dir_pattern: bool,
        requires_dir_descendant: bool,
        ends_with_globstar: bool,
    },
}

#[derive(Debug, Clone)]
pub struct CompiledPattern {
    pub include: Option<bool>,
    pub kind: Option<PatternKind>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum PatternError {
    InvalidPattern,
}

impl CompiledPattern {
    pub fn compile(raw: &str, errors: ErrorMode) -> Result<Self, PatternError> {
        let s = strip_trailing_ws(raw);
        if s.starts_with('#') {
            return Ok(Self {
                include: None,
                kind: None,
            });
        }

        if s.is_empty() {
            return Ok(Self {
                include: None,
                kind: None,
            });
        }

        let (include, rest) = if let Some(stripped) = s.strip_prefix('!') {
            if stripped.is_empty() {
                return Err(PatternError::InvalidPattern);
            }
            (false, stripped)
        } else {
            (true, s)
        };

        if rest == "/" {
            return Ok(Self {
                include: None,
                kind: None,
            });
        }

        let orig_segs = split_pattern(rest);
        let is_dir_pattern = orig_segs.last().is_some_and(|seg| seg.is_empty());

        if orig_segs[0] == "\\" {
            return if errors == ErrorMode::Raise {
                Err(PatternError::InvalidPattern)
            } else {
                Ok(Self {
                    include: None,
                    kind: None,
                })
            };
        }

        if is_dir_pattern
            && orig_segs.len() >= 2
            && has_ending_escape(&orig_segs[orig_segs.len() - 2])
        {
            return if errors == ErrorMode::Raise {
                Err(PatternError::InvalidPattern)
            } else {
                Ok(Self {
                    include: None,
                    kind: None,
                })
            };
        }

        let requires_dir_descendant = is_dir_pattern
            && orig_segs.len() > 2
            && orig_segs[orig_segs.len() - 2] == "**"
            && orig_segs[..orig_segs.len() - 2]
                .iter()
                .any(|seg| !seg.is_empty() && seg != "**");

        // Collapse ***+ segments to "**".
        let mut segs: Vec<String> = orig_segs
            .into_iter()
            .map(|seg| {
                if !seg.is_empty() && seg.bytes().all(|b| b == b'*') && seg.len() >= 3 {
                    "**".to_string()
                } else {
                    seg
                }
            })
            .collect();

        if segs[0].is_empty() {
            segs.remove(0);
        } else if (segs.len() == 1 || (segs.len() == 2 && segs[1].is_empty())) && segs[0] != "**" {
            segs.insert(0, "**".to_string());
        }

        if segs.is_empty() {
            return Err(PatternError::InvalidPattern);
        }

        if segs.last().is_some_and(|seg| seg.is_empty()) {
            if let Some(last) = segs.last_mut() {
                *last = "**".to_string();
            }
        }

        // Collapse duplicate "**".
        let mut i = segs.len();
        while i > 1 {
            i -= 1;
            if segs[i - 1] == "**" && segs[i] == "**" {
                segs.remove(i);
            }
        }

        if segs.len() == 1 && segs[0] == "**" {
            let kind = if is_dir_pattern {
                PatternKind::MatchAllDirs
            } else {
                PatternKind::MatchAll
            };
            return Ok(Self {
                include: Some(include),
                kind: Some(kind),
            });
        }

        if segs.len() == 2 && segs[0] == "**" && segs[1] == "*" {
            return Ok(Self {
                include: Some(include),
                kind: Some(PatternKind::MatchAll),
            });
        }

        if segs.len() == 3
            && segs[0] == "**"
            && segs[1] == "*"
            && segs[2] == "**"
            && is_dir_pattern
            && !requires_dir_descendant
        {
            return Ok(Self {
                include: Some(include),
                kind: Some(PatternKind::MatchAllDirs),
            });
        }

        let seg_errors = match errors {
            ErrorMode::Null => ErrorMode::Raise,
            other => other,
        };

        let end = segs.len() - 1;
        let mut compiled_segs = Vec::with_capacity(segs.len());
        for (idx, mut seg) in segs.into_iter().enumerate() {
            if idx < end && seg != "**\\" && has_ending_escape(&seg) {
                seg.pop();
            }
            if seg == "**" {
                compiled_segs.push(SegmentMatcher::GlobStar);
            } else if seg == "**\\" {
                compiled_segs.push(SegmentMatcher::DoubleStarBackslash);
            } else if seg == "*" {
                compiled_segs.push(SegmentMatcher::WildcardAll);
            } else {
                match compile_segment_glob(&seg, seg_errors) {
                    Ok(m) => compiled_segs.push(m),
                    Err(e) => {
                        return if errors == ErrorMode::Raise {
                            Err(e)
                        } else {
                            Ok(Self {
                                include: None,
                                kind: None,
                            })
                        };
                    }
                }
            }
        }

        let ends_with_globstar = matches!(compiled_segs.last(), Some(SegmentMatcher::GlobStar));

        Ok(Self {
            include: Some(include),
            kind: Some(PatternKind::Segments {
                segments: compiled_segs,
                is_dir_pattern,
                requires_dir_descendant,
                ends_with_globstar,
            }),
        })
    }
}

#[derive(Debug, Clone, Copy, Default)]
pub struct MatchOutcome {
    pub is_ancestor: bool,
    pub is_self: bool,
}

/// How a pattern matched a path. Git, and `pathspec.GitIgnoreSpec`, rank a pattern that matches
/// the path itself above one that only matches it as a directory, whatever their order.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum MatchRank {
    Directory,
    Path,
}

impl CompiledPattern {
    /// Rank this pattern's match against a path, or `None` if it does not match.
    pub fn rank(&self, path_segs: &[&str], has_trailing_slash: bool) -> Option<MatchRank> {
        let outcome = self.match_segments(path_segs, has_trailing_slash);
        if !outcome.is_self && !outcome.is_ancestor {
            return None;
        }
        Some(match &self.kind {
            // `*` and `**` match the path itself.
            Some(PatternKind::MatchAll) => MatchRank::Path,
            // A trailing slash (`dir/`, `!dir/`, `**/`) always names a directory.
            Some(PatternKind::MatchAllDirs) => MatchRank::Directory,
            Some(PatternKind::Segments {
                is_dir_pattern: true,
                ..
            }) => MatchRank::Directory,
            // `dir/**` is about what is inside `dir`.
            Some(PatternKind::Segments {
                ends_with_globstar: true,
                ..
            }) => MatchRank::Path,
            // `name` matched the path itself, unless the path is written as a directory.
            _ if outcome.is_self && !has_trailing_slash => MatchRank::Path,
            _ => MatchRank::Directory,
        })
    }

    /// Whether `rank` would be `MatchRank::Path`. Much cheaper than `rank`, because it never tries
    /// the path's parent directories.
    pub fn matches_path(&self, path_segs: &[&str], has_trailing_slash: bool) -> bool {
        match &self.kind {
            Some(PatternKind::MatchAll) => !path_segs.is_empty(),
            Some(PatternKind::Segments {
                segments,
                is_dir_pattern: false,
                ends_with_globstar,
                ..
            }) => {
                if *ends_with_globstar {
                    match_prefix_for_trailing_globstar(
                        &segments[..segments.len() - 1],
                        path_segs,
                        has_trailing_slash,
                    )
                } else {
                    !has_trailing_slash && match_exact_segments(segments, path_segs)
                }
            }
            _ => false,
        }
    }

    /// Evaluate this pattern against a normalized path split into `path_segs` and `has_trailing_slash`.
    pub fn match_segments(&self, path_segs: &[&str], has_trailing_slash: bool) -> MatchOutcome {
        let Some(kind) = &self.kind else {
            return MatchOutcome::default();
        };
        if path_segs.is_empty() {
            return MatchOutcome::default();
        }
        match kind {
            PatternKind::MatchAll => MatchOutcome {
                is_ancestor: false,
                is_self: true,
            },
            PatternKind::MatchAllDirs => MatchOutcome {
                is_ancestor: path_segs.len() > 1,
                is_self: has_trailing_slash,
            },
            PatternKind::Segments {
                segments,
                is_dir_pattern,
                requires_dir_descendant,
                ends_with_globstar,
            } => {
                if !*is_dir_pattern && *ends_with_globstar {
                    // Ends with `**` (not trailing slash): the regex is `^prefix/`, so it matches
                    // anything below `prefix`, and `prefix` itself when written as a directory.
                    // Does not set `is_ancestor` via ps_d, only `is_self`.
                    let prefix = &segments[..segments.len() - 1];
                    let matched =
                        match_prefix_for_trailing_globstar(prefix, path_segs, has_trailing_slash);
                    return MatchOutcome {
                        is_ancestor: false,
                        is_self: matched,
                    };
                }

                if *is_dir_pattern {
                    // Ends with `**` representing trailing `/`.
                    let prefix = &segments[..segments.len() - 1];
                    let mut out = MatchOutcome::default();
                    for k in 1..=path_segs.len() {
                        if k == path_segs.len() && !has_trailing_slash {
                            continue;
                        }
                        let matched = if *requires_dir_descendant {
                            match_prefix_for_trailing_globstar(prefix, &path_segs[..k], false)
                        } else {
                            match_exact_segments(prefix, &path_segs[..k])
                        };
                        if matched {
                            if k < path_segs.len() {
                                out.is_ancestor = true;
                            } else {
                                out.is_self = true;
                            }
                            if out.is_ancestor && out.is_self {
                                break;
                            }
                        }
                    }
                    return out;
                }

                // Normal pattern ending with a segment (not `**`).
                let mut out = MatchOutcome::default();
                for k in 1..=path_segs.len() {
                    if match_exact_segments(segments, &path_segs[..k]) {
                        if k < path_segs.len() {
                            out.is_ancestor = true;
                        } else {
                            out.is_self = true;
                        }
                        if out.is_ancestor && out.is_self {
                            break;
                        }
                    }
                }
                out
            }
        }
    }
}

/// Match `prefix` against a leading part of `segs` that is followed by a `/`. That is a strict
/// prefix, or all of `segs` when the path ends in a slash (`has_trailing_slash`).
fn match_prefix_for_trailing_globstar(
    prefix: &[SegmentMatcher],
    segs: &[&str],
    has_trailing_slash: bool,
) -> bool {
    let longest = if has_trailing_slash {
        segs.len()
    } else {
        segs.len().saturating_sub(1)
    };
    (1..=longest).any(|k| match_exact_segments(prefix, &segs[..k]))
}

/// Match `pat_segs` against `path_segs` exactly.
fn match_exact_segments(pat_segs: &[SegmentMatcher], path_segs: &[&str]) -> bool {
    // A single-name rule such as `*.so` compiles to `**/name`, which only depends on the last segment.
    if let [SegmentMatcher::GlobStar, name] = pat_segs {
        if !matches!(
            name,
            SegmentMatcher::GlobStar | SegmentMatcher::DoubleStarBackslash
        ) {
            return path_segs.last().is_some_and(|last| name.matches(last));
        }
    }
    match_segs_rec(pat_segs, path_segs)
}

fn match_segs_rec(pat: &[SegmentMatcher], path: &[&str]) -> bool {
    let mut pi = 0;
    let mut si = 0;
    let mut star_pi: Option<usize> = None;
    let mut star_si: usize = 0;

    while si < path.len() {
        if pi < pat.len() {
            match &pat[pi] {
                SegmentMatcher::GlobStar => {
                    star_pi = Some(pi);
                    star_si = si;
                    pi += 1;
                    continue;
                }
                SegmentMatcher::DoubleStarBackslash => {
                    // Matches one or more segments (`(?s:.+)`).
                    for next_si in (si + 1)..=path.len() {
                        if match_segs_rec(&pat[pi + 1..], &path[next_si..]) {
                            return true;
                        }
                    }
                    return false;
                }
                seg_m => {
                    if seg_m.matches(path[si]) {
                        pi += 1;
                        si += 1;
                        continue;
                    }
                }
            }
        }

        if let Some(sp) = star_pi {
            pi = sp + 1;
            star_si += 1;
            si = star_si;
        } else {
            return false;
        }
    }

    while pi < pat.len() && matches!(pat[pi], SegmentMatcher::GlobStar) {
        pi += 1;
    }

    pi == pat.len()
}

impl SegmentMatcher {
    #[inline]
    pub fn matches(&self, seg: &str) -> bool {
        match self {
            SegmentMatcher::Literal(lit) => seg == lit,
            SegmentMatcher::WildcardAll => !seg.is_empty(),
            SegmentMatcher::PrefixLiteral(pre) => seg.starts_with(pre),
            SegmentMatcher::SuffixLiteral(suf) => seg.ends_with(suf),
            SegmentMatcher::Glob(tokens) => match_glob_tokens(tokens, seg),
            SegmentMatcher::GlobStar | SegmentMatcher::DoubleStarBackslash => true,
        }
    }
}

fn match_glob_tokens(tokens: &[GlobToken], s: &str) -> bool {
    let chars: Vec<char> = s.chars().collect();
    let mut ti = 0;
    let mut ci = 0;
    let mut star_ti: Option<usize> = None;
    let mut star_ci: usize = 0;

    while ci < chars.len() {
        if ti < tokens.len() {
            match &tokens[ti] {
                GlobToken::Star => {
                    star_ti = Some(ti);
                    star_ci = ci;
                    ti += 1;
                    continue;
                }
                GlobToken::AnyChar => {
                    ti += 1;
                    ci += 1;
                    continue;
                }
                GlobToken::Literal(c) => {
                    if chars[ci] == *c {
                        ti += 1;
                        ci += 1;
                        continue;
                    }
                }
                GlobToken::CharClass {
                    negated,
                    chars: cc,
                    ranges,
                } => {
                    let ch = chars[ci];
                    let in_set =
                        cc.contains(&ch) || ranges.iter().any(|&(lo, hi)| ch >= lo && ch <= hi);
                    if in_set != *negated {
                        ti += 1;
                        ci += 1;
                        continue;
                    }
                }
            }
        }

        if let Some(st) = star_ti {
            ti = st + 1;
            star_ci += 1;
            ci = star_ci;
        } else {
            return false;
        }
    }

    while ti < tokens.len() && matches!(tokens[ti], GlobToken::Star) {
        ti += 1;
    }

    ti == tokens.len()
}

/// Engine holding a sequence of compiled gitignore patterns.
#[derive(Debug, Clone)]
pub struct GitIgnoreEngine {
    patterns: Vec<(usize, CompiledPattern)>,
}

impl GitIgnoreEngine {
    pub fn from_lines<'a>(
        lines: impl IntoIterator<Item = &'a str>,
        errors: ErrorMode,
    ) -> Result<Self, PatternError> {
        let mut patterns = Vec::new();
        for (idx, line) in lines.into_iter().enumerate() {
            if line.is_empty() {
                continue;
            }
            let pat = CompiledPattern::compile(line, errors)?;
            if pat.include.is_some() {
                patterns.push((idx, pat));
            }
        }
        // Reverse order for fast first-match evaluation? Wait: in GitIgnoreSpec,
        // we need to track both dir_include and file_include, and reversing
        // means the first match is the last in original order!
        patterns.reverse();
        Ok(Self { patterns })
    }

    #[inline]
    pub fn match_file(&self, norm_file: &str) -> (Option<bool>, Option<usize>) {
        if norm_file.is_empty() {
            return (None, None);
        }

        let has_trailing_slash = norm_file.ends_with('/');
        let trimmed = if has_trailing_slash {
            &norm_file[..norm_file.len() - 1]
        } else {
            norm_file
        };
        if trimmed.is_empty() {
            return (None, None);
        }

        let mut path_segs: Vec<&str> = Vec::with_capacity(8);
        let bytes = trimmed.as_bytes();
        let mut start = 0;
        while let Some(off) = simd::find_byte(&bytes[start..], b'/') {
            path_segs.push(&trimmed[start..start + off]);
            start += off + 1;
        }
        path_segs.push(&trimmed[start..]);

        // Patterns are stored last-first. The last pattern matching the path itself wins; only if
        // there is none does the last pattern matching one of its directories decide.
        let mut by_directory = (None, None);
        for &(idx, ref pat) in &self.patterns {
            let Some(inc) = pat.include else {
                continue;
            };
            // Once a directory match is held, only a match on the path itself can replace it.
            if by_directory.0.is_some() {
                if pat.matches_path(&path_segs, has_trailing_slash) {
                    return (Some(inc), Some(idx));
                }
                continue;
            }
            match pat.rank(&path_segs, has_trailing_slash) {
                Some(MatchRank::Path) => return (Some(inc), Some(idx)),
                Some(MatchRank::Directory) => by_directory = (Some(inc), Some(idx)),
                None => {}
            }
        }

        by_directory
    }
}

fn strip_trailing_ws(mut s: &str) -> &str {
    s = s.strip_suffix('\n').unwrap_or(s);
    s = s.strip_suffix('\r').unwrap_or(s);

    let bytes = s.as_bytes();
    let mut i = bytes.len();
    if i == 0 || bytes[i - 1] != b' ' {
        return s;
    }
    i -= 1;
    while i > 0 && bytes[i - 1] == b' ' {
        i -= 1;
    }
    let mut last_ws = i;
    let mut bs_count = 0;
    while i > 0 && bytes[i - 1] == b'\\' {
        i -= 1;
        bs_count += 1;
    }
    if bs_count % 2 == 1 {
        last_ws += 1;
    }
    &s[..last_ws]
}

#[inline]
fn has_ending_escape(s: &str) -> bool {
    let bs = s.bytes().rev().take_while(|&b| b == b'\\').count();
    bs % 2 == 1
}

fn split_pattern(pattern: &str) -> Vec<String> {
    if simd::find_any_byte2(pattern.as_bytes(), b'[', b'/').is_none()
        || simd::find_byte(pattern.as_bytes(), b'[').is_none()
        || simd::find_byte(pattern.as_bytes(), b'/').is_none()
    {
        return pattern.split('/').map(ToString::to_string).collect();
    }

    let bytes = pattern.as_bytes();
    let mut segments = Vec::new();
    let mut start = 0;
    let mut i = 0;
    while i < bytes.len() {
        if bytes[i] == b'\\' && i + 1 < bytes.len() && bytes[i + 1] != b'/' {
            i += 2;
            continue;
        }
        if bytes[i] == b'[' {
            let mut j = i + 1;
            if j < bytes.len() && (bytes[j] == b'!' || bytes[j] == b'^') {
                j += 1;
            }
            if j < bytes.len() && bytes[j] == b']' {
                j += 1;
            }
            while j < bytes.len() && bytes[j] != b']' {
                if bytes[j] == b'\\' {
                    j += 2;
                } else if j + 1 < bytes.len() && &bytes[j..j + 2] == b"[:" {
                    if let Some(close) = pattern[j + 2..].find(":]") {
                        j = j + 2 + close + 2;
                    } else {
                        j = bytes.len();
                        break;
                    }
                } else {
                    j += 1;
                }
            }
            if j < bytes.len() {
                i = j + 1;
                continue;
            }
        }
        if bytes[i] == b'/' {
            segments.push(pattern[start..i].to_string());
            start = i + 1;
        }
        i += 1;
    }
    segments.push(pattern[start..].to_string());

    if segments[0].contains('/')
        && (segments.len() == 1 || (segments.len() == 2 && segments[1].is_empty()))
    {
        segments.insert(0, String::new());
    }
    segments
}

fn compile_segment_glob(pattern: &str, errors: ErrorMode) -> Result<SegmentMatcher, PatternError> {
    // Fast path: no glob metacharacters (`*`, `?`, `[`, `\`).
    if simd::find_any_byte4(pattern.as_bytes(), b'*', b'?', b'[', b'\\').is_none() {
        return Ok(SegmentMatcher::Literal(pattern.to_string()));
    }

    let chars: Vec<char> = pattern.chars().collect();
    let end = chars.len();
    let mut i = 0;
    let mut escape = false;
    let mut tokens: Vec<GlobToken> = Vec::with_capacity(end);

    while i < end {
        let ch = chars[i];
        i += 1;
        if escape {
            escape = false;
            tokens.push(GlobToken::Literal(ch));
        } else if ch == '\\' {
            escape = true;
        } else if ch == '*' {
            while i < end && chars[i] == '*' {
                i += 1;
            }
            tokens.push(GlobToken::Star);
        } else if ch == '?' {
            tokens.push(GlobToken::AnyChar);
        } else if ch == '[' {
            let bracket_start = i - 1;
            let mut j = i;
            if j < end && (chars[j] == '!' || chars[j] == '^') {
                j += 1;
            }
            if j < end && chars[j] == ']' {
                j += 1;
            }
            while j < end && chars[j] != ']' {
                if chars[j] == '\\' {
                    j += 2;
                } else if j + 1 < end && chars[j] == '[' && chars[j + 1] == ':' {
                    let mut k = j + 2;
                    let mut found = false;
                    while k + 1 < end {
                        if chars[k] == ':' && chars[k + 1] == ']' {
                            j = k + 2;
                            found = true;
                            break;
                        }
                        k += 1;
                    }
                    if !found {
                        j = end;
                        break;
                    }
                } else {
                    j += 1;
                }
            }

            if j < end {
                let close_idx = j;
                let mut negated = false;
                if chars[i] == '!' || chars[i] == '^' {
                    negated = true;
                    i += 1;
                }
                match parse_bracket_body(&chars[i..close_idx]) {
                    Ok((cc, ranges)) => {
                        if !negated && cc.is_empty() && ranges.is_empty() {
                            return Err(PatternError::InvalidPattern);
                        }
                        tokens.push(GlobToken::CharClass {
                            negated,
                            chars: cc,
                            ranges,
                        });
                    }
                    Err(e) => {
                        if errors == ErrorMode::Raise {
                            return Err(e);
                        }
                        for &bc in &chars[bracket_start..=close_idx] {
                            tokens.push(GlobToken::Literal(bc));
                        }
                    }
                }
                i = close_idx + 1;
            } else if errors == ErrorMode::Raise {
                return Err(PatternError::InvalidPattern);
            } else {
                tokens.push(GlobToken::Literal('['));
            }
        } else {
            tokens.push(GlobToken::Literal(ch));
        }
    }

    if escape {
        return Err(PatternError::InvalidPattern);
    }

    // Optimize common glob shapes.
    if tokens.iter().all(|t| matches!(t, GlobToken::Literal(_))) {
        let lit: String = tokens
            .into_iter()
            .filter_map(|t| match t {
                GlobToken::Literal(c) => Some(c),
                _ => None,
            })
            .collect();
        return Ok(SegmentMatcher::Literal(lit));
    }

    if tokens.len() >= 2
        && matches!(tokens[0], GlobToken::Star)
        && tokens[1..]
            .iter()
            .all(|t| matches!(t, GlobToken::Literal(_)))
    {
        let suf: String = tokens[1..]
            .iter()
            .filter_map(|t| match t {
                GlobToken::Literal(c) => Some(*c),
                _ => None,
            })
            .collect();
        return Ok(SegmentMatcher::SuffixLiteral(suf));
    }

    if tokens.len() >= 2
        && matches!(tokens.last(), Some(GlobToken::Star))
        && tokens[..tokens.len() - 1]
            .iter()
            .all(|t| matches!(t, GlobToken::Literal(_)))
    {
        let pre: String = tokens[..tokens.len() - 1]
            .iter()
            .filter_map(|t| match t {
                GlobToken::Literal(c) => Some(*c),
                _ => None,
            })
            .collect();
        return Ok(SegmentMatcher::PrefixLiteral(pre));
    }

    Ok(SegmentMatcher::Glob(tokens))
}

type BracketParts = (Vec<char>, Vec<(char, char)>);

fn parse_bracket_body(body: &[char]) -> Result<BracketParts, PatternError> {
    let mut cc = Vec::new();
    let mut ranges = Vec::new();
    let mut k = 0;
    while k < body.len() {
        // POSIX class [:name:]
        if k + 1 < body.len() && body[k] == '[' && body[k + 1] == ':' {
            if let Some(rel_end) = body[k + 2..].windows(2).position(|w| w == [':', ']']) {
                let name: String = body[k + 2..k + 2 + rel_end].iter().collect();
                if name.starts_with('^') {
                    return Err(PatternError::InvalidPattern);
                }
                push_posix_class(&name, &mut cc, &mut ranges)?;
                k = k + 2 + rel_end + 2;
                continue;
            }
        }

        // Character range a-b (not followed by [:).
        let (start_ch, after_start) = if body[k] == '\\' && k + 1 < body.len() {
            (body[k + 1], k + 2)
        } else {
            (body[k], k + 1)
        };

        if after_start + 1 < body.len()
            && body[after_start] == '-'
            && !(after_start + 2 < body.len()
                && body[after_start + 1] == '['
                && body[after_start + 2] == ':')
        {
            let (end_ch, after_end) =
                if body[after_start + 1] == '\\' && after_start + 2 < body.len() {
                    (body[after_start + 2], after_start + 3)
                } else {
                    (body[after_start + 1], after_start + 2)
                };

            if start_ch > end_ch {
                return Err(PatternError::InvalidPattern);
            }

            if start_ch == '/' && end_ch == '/' {
                // Skip slash-only range.
            } else if start_ch == '/' {
                ranges.push(('0', end_ch));
            } else if end_ch == '/' {
                ranges.push((start_ch, '.'));
            } else if start_ch < '/' && '/' < end_ch {
                ranges.push((start_ch, '.'));
                ranges.push(('0', end_ch));
            } else {
                ranges.push((start_ch, end_ch));
            }
            k = after_end;
            continue;
        }

        if start_ch != '/' {
            cc.push(start_ch);
        }
        k = after_start;
    }
    Ok((cc, ranges))
}

fn push_posix_class(
    name: &str,
    cc: &mut Vec<char>,
    ranges: &mut Vec<(char, char)>,
) -> Result<(), PatternError> {
    match name {
        "alnum" => {
            ranges.push(('0', '9'));
            ranges.push(('A', 'Z'));
            ranges.push(('a', 'z'));
        }
        "alpha" => {
            ranges.push(('A', 'Z'));
            ranges.push(('a', 'z'));
        }
        "blank" => {
            cc.push('\t');
            cc.push(' ');
        }
        "cntrl" => {
            ranges.push(('\x00', '\x1f'));
            cc.push('\x7f');
        }
        "digit" => ranges.push(('0', '9')),
        "graph" => {
            ranges.push(('!', '.'));
            ranges.push(('0', '~'));
        }
        "lower" => ranges.push(('a', 'z')),
        "print" => {
            ranges.push((' ', '.'));
            ranges.push(('0', '~'));
        }
        "punct" => {
            ranges.push(('!', '.'));
            ranges.push((':', '@'));
            ranges.push(('[', '`'));
            ranges.push(('{', '~'));
        }
        "space" => {
            cc.extend_from_slice(&['\t', '\n', '\r', ' ']);
        }
        "upper" => ranges.push(('A', 'Z')),
        "xdigit" => {
            ranges.push(('0', '9'));
            ranges.push(('A', 'F'));
            ranges.push(('a', 'f'));
        }
        _ => return Err(PatternError::InvalidPattern),
    }
    Ok(())
}
