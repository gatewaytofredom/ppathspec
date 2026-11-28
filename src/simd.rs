//! Runtime-dispatched SIMD byte scanning kernels (AVX2 / SSE2 / ARM64 NEON + scalar).

/// Scalar fallback for finding the first occurrence of `needle` in `haystack`.
#[inline]
pub fn find_byte_scalar(haystack: &[u8], needle: u8) -> Option<usize> {
    haystack.iter().position(|&b| b == needle)
}

/// Scalar fallback for finding the first occurrence of either `b0` or `b1`.
#[inline]
pub fn find_any_byte2_scalar(haystack: &[u8], b0: u8, b1: u8) -> Option<usize> {
    haystack.iter().position(|&b| b == b0 || b == b1)
}

/// Scalar fallback for finding the first occurrence of any of 4 bytes.
#[inline]
pub fn find_any_byte4_scalar(haystack: &[u8], b0: u8, b1: u8, b2: u8, b3: u8) -> Option<usize> {
    haystack
        .iter()
        .position(|&b| b == b0 || b == b1 || b == b2 || b == b3)
}

/// Find the first occurrence of `needle` in `haystack` using runtime-dispatched SIMD.
#[inline]
pub fn find_byte(haystack: &[u8], needle: u8) -> Option<usize> {
    #[cfg(target_arch = "x86_64")]
    {
        if haystack.len() >= 32 && is_x86_feature_detected!("avx2") {
            // SAFETY: AVX2 availability was just checked via cpuid.
            return unsafe { find_byte_avx2(haystack, needle) };
        }
        if haystack.len() >= 16 {
            // SAFETY: SSE2 is guaranteed on all x86_64 targets.
            return unsafe { find_byte_sse2(haystack, needle) };
        }
        find_byte_scalar(haystack, needle)
    }
    #[cfg(target_arch = "aarch64")]
    {
        if haystack.len() >= 16 {
            // SAFETY: NEON is guaranteed on all aarch64 targets.
            return unsafe { find_byte_neon(haystack, needle) };
        }
        find_byte_scalar(haystack, needle)
    }
    #[cfg(not(any(target_arch = "x86_64", target_arch = "aarch64")))]
    {
        find_byte_scalar(haystack, needle)
    }
}

/// Find the first occurrence of `b0` or `b1` in `haystack` using runtime-dispatched SIMD.
#[inline]
pub fn find_any_byte2(haystack: &[u8], b0: u8, b1: u8) -> Option<usize> {
    #[cfg(target_arch = "x86_64")]
    {
        if haystack.len() >= 32 && is_x86_feature_detected!("avx2") {
            // SAFETY: AVX2 availability was just checked via cpuid.
            return unsafe { find_any_byte2_avx2(haystack, b0, b1) };
        }
        if haystack.len() >= 16 {
            // SAFETY: SSE2 is guaranteed on all x86_64 targets.
            return unsafe { find_any_byte2_sse2(haystack, b0, b1) };
        }
        find_any_byte2_scalar(haystack, b0, b1)
    }
    #[cfg(target_arch = "aarch64")]
    {
        if haystack.len() >= 16 {
            // SAFETY: NEON is guaranteed on all aarch64 targets.
            return unsafe { find_any_byte2_neon(haystack, b0, b1) };
        }
        find_any_byte2_scalar(haystack, b0, b1)
    }
    #[cfg(not(any(target_arch = "x86_64", target_arch = "aarch64")))]
    {
        find_any_byte2_scalar(haystack, b0, b1)
    }
}

/// Find the first occurrence of any of `b0..=b3` in `haystack` using runtime-dispatched SIMD.
#[inline]
pub fn find_any_byte4(haystack: &[u8], b0: u8, b1: u8, b2: u8, b3: u8) -> Option<usize> {
    #[cfg(target_arch = "x86_64")]
    {
        if haystack.len() >= 32 && is_x86_feature_detected!("avx2") {
            // SAFETY: AVX2 availability was just checked via cpuid.
            return unsafe { find_any_byte4_avx2(haystack, b0, b1, b2, b3) };
        }
        if haystack.len() >= 16 {
            // SAFETY: SSE2 is guaranteed on all x86_64 targets.
            return unsafe { find_any_byte4_sse2(haystack, b0, b1, b2, b3) };
        }
        find_any_byte4_scalar(haystack, b0, b1, b2, b3)
    }
    #[cfg(target_arch = "aarch64")]
    {
        if haystack.len() >= 16 {
            // SAFETY: NEON is guaranteed on all aarch64 targets.
            return unsafe { find_any_byte4_neon(haystack, b0, b1, b2, b3) };
        }
        find_any_byte4_scalar(haystack, b0, b1, b2, b3)
    }
    #[cfg(not(any(target_arch = "x86_64", target_arch = "aarch64")))]
    {
        find_any_byte4_scalar(haystack, b0, b1, b2, b3)
    }
}

#[cfg(target_arch = "x86_64")]
#[target_feature(enable = "avx2")]
unsafe fn find_byte_avx2(haystack: &[u8], needle: u8) -> Option<usize> {
    use std::arch::x86_64::*;
    let len = haystack.len();
    let ptr = haystack.as_ptr();
    let target = _mm256_set1_epi8(needle as i8);
    let mut i = 0;
    while i + 32 <= len {
        let chunk = _mm256_loadu_si256(ptr.add(i) as *const __m256i);
        let eq = _mm256_cmpeq_epi8(chunk, target);
        let mask = _mm256_movemask_epi8(eq) as u32;
        if mask != 0 {
            return Some(i + mask.trailing_zeros() as usize);
        }
        i += 32;
    }
    find_byte_scalar(&haystack[i..], needle).map(|off| i + off)
}

#[cfg(target_arch = "x86_64")]
#[target_feature(enable = "sse2")]
unsafe fn find_byte_sse2(haystack: &[u8], needle: u8) -> Option<usize> {
    use std::arch::x86_64::*;
    let len = haystack.len();
    let ptr = haystack.as_ptr();
    let target = _mm_set1_epi8(needle as i8);
    let mut i = 0;
    while i + 16 <= len {
        let chunk = _mm_loadu_si128(ptr.add(i) as *const __m128i);
        let eq = _mm_cmpeq_epi8(chunk, target);
        let mask = _mm_movemask_epi8(eq) as u32;
        if mask != 0 {
            return Some(i + mask.trailing_zeros() as usize);
        }
        i += 16;
    }
    find_byte_scalar(&haystack[i..], needle).map(|off| i + off)
}

#[cfg(target_arch = "x86_64")]
#[target_feature(enable = "avx2")]
unsafe fn find_any_byte2_avx2(haystack: &[u8], b0: u8, b1: u8) -> Option<usize> {
    use std::arch::x86_64::*;
    let len = haystack.len();
    let ptr = haystack.as_ptr();
    let v0 = _mm256_set1_epi8(b0 as i8);
    let v1 = _mm256_set1_epi8(b1 as i8);
    let mut i = 0;
    while i + 32 <= len {
        let chunk = _mm256_loadu_si256(ptr.add(i) as *const __m256i);
        let eq = _mm256_or_si256(_mm256_cmpeq_epi8(chunk, v0), _mm256_cmpeq_epi8(chunk, v1));
        let mask = _mm256_movemask_epi8(eq) as u32;
        if mask != 0 {
            return Some(i + mask.trailing_zeros() as usize);
        }
        i += 32;
    }
    find_any_byte2_scalar(&haystack[i..], b0, b1).map(|off| i + off)
}

#[cfg(target_arch = "x86_64")]
#[target_feature(enable = "sse2")]
unsafe fn find_any_byte2_sse2(haystack: &[u8], b0: u8, b1: u8) -> Option<usize> {
    use std::arch::x86_64::*;
    let len = haystack.len();
    let ptr = haystack.as_ptr();
    let v0 = _mm_set1_epi8(b0 as i8);
    let v1 = _mm_set1_epi8(b1 as i8);
    let mut i = 0;
    while i + 16 <= len {
        let chunk = _mm_loadu_si128(ptr.add(i) as *const __m128i);
        let eq = _mm_or_si128(_mm_cmpeq_epi8(chunk, v0), _mm_cmpeq_epi8(chunk, v1));
        let mask = _mm_movemask_epi8(eq) as u32;
        if mask != 0 {
            return Some(i + mask.trailing_zeros() as usize);
        }
        i += 16;
    }
    find_any_byte2_scalar(&haystack[i..], b0, b1).map(|off| i + off)
}

#[cfg(target_arch = "x86_64")]
#[target_feature(enable = "avx2")]
unsafe fn find_any_byte4_avx2(haystack: &[u8], b0: u8, b1: u8, b2: u8, b3: u8) -> Option<usize> {
    use std::arch::x86_64::*;
    let len = haystack.len();
    let ptr = haystack.as_ptr();
    let v0 = _mm256_set1_epi8(b0 as i8);
    let v1 = _mm256_set1_epi8(b1 as i8);
    let v2 = _mm256_set1_epi8(b2 as i8);
    let v3 = _mm256_set1_epi8(b3 as i8);
    let mut i = 0;
    while i + 32 <= len {
        let chunk = _mm256_loadu_si256(ptr.add(i) as *const __m256i);
        let eq01 = _mm256_or_si256(_mm256_cmpeq_epi8(chunk, v0), _mm256_cmpeq_epi8(chunk, v1));
        let eq23 = _mm256_or_si256(_mm256_cmpeq_epi8(chunk, v2), _mm256_cmpeq_epi8(chunk, v3));
        let eq = _mm256_or_si256(eq01, eq23);
        let mask = _mm256_movemask_epi8(eq) as u32;
        if mask != 0 {
            return Some(i + mask.trailing_zeros() as usize);
        }
        i += 32;
    }
    find_any_byte4_scalar(&haystack[i..], b0, b1, b2, b3).map(|off| i + off)
}

#[cfg(target_arch = "x86_64")]
#[target_feature(enable = "sse2")]
unsafe fn find_any_byte4_sse2(haystack: &[u8], b0: u8, b1: u8, b2: u8, b3: u8) -> Option<usize> {
    use std::arch::x86_64::*;
    let len = haystack.len();
    let ptr = haystack.as_ptr();
    let v0 = _mm_set1_epi8(b0 as i8);
    let v1 = _mm_set1_epi8(b1 as i8);
    let v2 = _mm_set1_epi8(b2 as i8);
    let v3 = _mm_set1_epi8(b3 as i8);
    let mut i = 0;
    while i + 16 <= len {
        let chunk = _mm_loadu_si128(ptr.add(i) as *const __m128i);
        let eq01 = _mm_or_si128(_mm_cmpeq_epi8(chunk, v0), _mm_cmpeq_epi8(chunk, v1));
        let eq23 = _mm_or_si128(_mm_cmpeq_epi8(chunk, v2), _mm_cmpeq_epi8(chunk, v3));
        let eq = _mm_or_si128(eq01, eq23);
        let mask = _mm_movemask_epi8(eq) as u32;
        if mask != 0 {
            return Some(i + mask.trailing_zeros() as usize);
        }
        i += 16;
    }
    find_any_byte4_scalar(&haystack[i..], b0, b1, b2, b3).map(|off| i + off)
}

#[cfg(target_arch = "aarch64")]
unsafe fn find_byte_neon(haystack: &[u8], needle: u8) -> Option<usize> {
    use std::arch::aarch64::*;
    let len = haystack.len();
    let ptr = haystack.as_ptr();
    let target = vdupq_n_u8(needle);
    let mut i = 0;
    while i + 16 <= len {
        let chunk = vld1q_u8(ptr.add(i));
        let eq = vceqq_u8(chunk, target);
        if vmaxvq_u8(eq) != 0 {
            return find_byte_scalar(&haystack[i..i + 16], needle).map(|off| i + off);
        }
        i += 16;
    }
    find_byte_scalar(&haystack[i..], needle).map(|off| i + off)
}

#[cfg(target_arch = "aarch64")]
unsafe fn find_any_byte2_neon(haystack: &[u8], b0: u8, b1: u8) -> Option<usize> {
    use std::arch::aarch64::*;
    let len = haystack.len();
    let ptr = haystack.as_ptr();
    let v0 = vdupq_n_u8(b0);
    let v1 = vdupq_n_u8(b1);
    let mut i = 0;
    while i + 16 <= len {
        let chunk = vld1q_u8(ptr.add(i));
        let eq = vorrq_u8(vceqq_u8(chunk, v0), vceqq_u8(chunk, v1));
        if vmaxvq_u8(eq) != 0 {
            return find_any_byte2_scalar(&haystack[i..i + 16], b0, b1).map(|off| i + off);
        }
        i += 16;
    }
    find_any_byte2_scalar(&haystack[i..], b0, b1).map(|off| i + off)
}

#[cfg(target_arch = "aarch64")]
unsafe fn find_any_byte4_neon(haystack: &[u8], b0: u8, b1: u8, b2: u8, b3: u8) -> Option<usize> {
    use std::arch::aarch64::*;
    let len = haystack.len();
    let ptr = haystack.as_ptr();
    let v0 = vdupq_n_u8(b0);
    let v1 = vdupq_n_u8(b1);
    let v2 = vdupq_n_u8(b2);
    let v3 = vdupq_n_u8(b3);
    let mut i = 0;
    while i + 16 <= len {
        let chunk = vld1q_u8(ptr.add(i));
        let eq = vorrq_u8(
            vorrq_u8(vceqq_u8(chunk, v0), vceqq_u8(chunk, v1)),
            vorrq_u8(vceqq_u8(chunk, v2), vceqq_u8(chunk, v3)),
        );
        if vmaxvq_u8(eq) != 0 {
            return find_any_byte4_scalar(&haystack[i..i + 16], b0, b1, b2, b3).map(|off| i + off);
        }
        i += 16;
    }
    find_any_byte4_scalar(&haystack[i..], b0, b1, b2, b3).map(|off| i + off)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_simd_alignment_find_byte() {
        let mut buf = [b'a'; 200];
        for align in 0..32 {
            for len in 0..=128 {
                let slice = &mut buf[align..align + len];
                slice.fill(b'a');
                assert_eq!(find_byte(slice, b'/'), None);
                for pos in 0..len {
                    slice[pos] = b'/';
                    assert_eq!(
                        find_byte(slice, b'/'),
                        find_byte_scalar(slice, b'/'),
                        "mismatch at align={align}, len={len}, pos={pos}"
                    );
                    slice[pos] = b'a';
                }
            }
        }
    }

    #[test]
    fn test_simd_alignment_find_any_byte2() {
        let mut buf = [b'x'; 200];
        for align in 0..32 {
            for len in 0..=128 {
                let slice = &mut buf[align..align + len];
                slice.fill(b'x');
                assert_eq!(find_any_byte2(slice, b'/', b'\\'), None);
                for pos in 0..len {
                    slice[pos] = if pos % 2 == 0 { b'/' } else { b'\\' };
                    assert_eq!(
                        find_any_byte2(slice, b'/', b'\\'),
                        find_any_byte2_scalar(slice, b'/', b'\\'),
                        "mismatch at align={align}, len={len}, pos={pos}"
                    );
                    slice[pos] = b'x';
                }
            }
        }
    }

    #[test]
    fn test_simd_alignment_find_any_byte4() {
        let mut buf = [b'z'; 200];
        let needles = *b"*?[\\";
        for align in 0..32 {
            for len in 0..=128 {
                let slice = &mut buf[align..align + len];
                slice.fill(b'z');
                assert_eq!(find_any_byte4(slice, b'*', b'?', b'[', b'\\'), None);
                for pos in 0..len {
                    slice[pos] = needles[pos % 4];
                    assert_eq!(
                        find_any_byte4(slice, b'*', b'?', b'[', b'\\'),
                        find_any_byte4_scalar(slice, b'*', b'?', b'[', b'\\'),
                        "mismatch at align={align}, len={len}, pos={pos}"
                    );
                    slice[pos] = b'z';
                }
            }
        }
    }
}
