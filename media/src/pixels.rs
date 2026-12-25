//! Row deltas on the one shared, acknowledged frame. No per-frame allocation.

// Each lane accumulates the exact bitwise AND for that byte position. Only
// the four alpha lanes matter. SIMD-friendly on baseline x86_64 and aarch64.
fn copy_opaque(src: &[u8], dst: &mut [u8]) -> bool {
    let mut src_groups = src.chunks_exact(16);
    let mut dst_groups = dst.chunks_exact_mut(16);
    let mut mask = [255u8; 16];
    for (group, out) in src_groups.by_ref().zip(dst_groups.by_ref()) {
        out.copy_from_slice(group);
        for i in 0..16 {
            mask[i] &= group[i];
        }
    }
    dst_groups
        .into_remainder()
        .copy_from_slice(src_groups.remainder());
    mask.iter().skip(3).step_by(4).all(|&v| v == 255)
        && src_groups
            .remainder()
            .chunks_exact(4)
            .all(|px| px[3] == 255)
}

#[derive(Debug, PartialEq)]
pub struct Change {
    pub opaque: bool,
    pub first: usize,
    pub end: usize,
}

// The shell only reads this plane. Unchanged rows inherit the previous
// all-opaque guarantee only *after* an exact comparison. A transparent frame
// cannot make that guarantee, even if its first and last rows are opaque.
pub fn update(
    data: &[u8],
    buf: &mut [u8],
    stride: usize,
    row: usize,
    previous: Option<bool>,
    hint: bool,
) -> Option<Change> {
    let force = previous.is_none();
    let mut opaque = hint;
    let mut first = usize::MAX;
    let mut end = 0;
    for (y, (line, dst)) in data
        .chunks(stride)
        .zip(buf.chunks_exact_mut(row))
        .enumerate()
    {
        let src = &line[..row];
        if !force && src == dst {
            if opaque && previous != Some(true) {
                opaque = src.chunks_exact(4).all(|px| px[3] == 255);
            }
            continue;
        }
        first = first.min(y);
        end = y + 1;
        if opaque {
            opaque = copy_opaque(src, dst);
        } else {
            dst.copy_from_slice(src);
        }
    }
    (first < end).then_some(Change { opaque, first, end })
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn transparent_outlier_at_any_offset() {
        for pixels in 1..98 {
            let mut src = vec![255; 4 * pixels];
            let mut dest = vec![0; 4 * pixels];
            assert!(copy_opaque(&src, &mut dest));
            for i in (3..src.len()).step_by(4) {
                for alpha in [0, 1, 127, 248, 254] {
                    src[i] = alpha;
                    assert!(!copy_opaque(&src, &mut dest));
                    assert_eq!(src, dest);
                }
                src[i] = 255;
            }
        }
    }
    #[test]
    fn row_padding() {
        let mut buf = [0; 8];
        let mut data = [1, 2, 3, 4, 9, 9, 9, 9, 5, 6, 7, 8];
        assert_eq!(
            update(&data, &mut buf, 8, 4, None, true),
            Some(Change {
                opaque: false,
                first: 0,
                end: 2
            })
        );
        assert_eq!(buf, [1, 2, 3, 4, 5, 6, 7, 8]);
        data[4] = 7;
        assert_eq!(update(&data, &mut buf, 8, 4, Some(false), true), None);
        data[11] = 9;
        assert_eq!(
            update(&data, &mut buf, 8, 4, Some(false), true),
            Some(Change {
                opaque: false,
                first: 1,
                end: 2
            })
        );
        assert_eq!(buf[7], 9);
    }
    #[test]
    fn alpha_and_color_changed_on_separate_lines() {
        for n in [1, 3, 4, 5, 19, 33, 320, 1921, 3840] {
            let mut data = vec![255; 4 * n * 17];
            let mut dest = data.clone();
            let mut last = None;
            for i in 0..190 {
                if i % 8 == 1 {
                    data[4 * n - 1] = 254;
                }
                if i % 8 == 5 {
                    data[4 * n - 1] = 255;
                }
                if i % 8 == 7 {
                    data[n * 24 + 3] = if i % 16 == 7 { 0 } else { 255 };
                }
                if i % 3 != 0 {
                    data[4 * n * 16] = i as u8;
                }
                let expected = (last.is_none() || data != dest)
                    .then(|| data.chunks_exact(4).all(|p| p[3] == 255));
                let changed = data
                    .chunks_exact(n * 4)
                    .zip(dest.chunks_exact(n * 4))
                    .enumerate()
                    .filter_map(|(i, (a, b))| (last.is_none() || a != b).then_some(i))
                    .collect::<Vec<_>>();
                let patch = update(&data, &mut dest, 4 * n, 4 * n, last, true);
                if let Some(ref p) = patch {
                    assert_eq!(Some(&p.first), changed.first());
                    assert_eq!(Some(&(p.end - 1)), changed.last());
                }
                let change = patch.map(|c| c.opaque);
                assert_eq!(change, expected);
                assert_eq!(data, dest);
                last = change.or(last);
            }
        }
    }
}
