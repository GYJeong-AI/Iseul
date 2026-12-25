//! rustc -O --edition=2021 tests/alpha_cost.rs -o build/alpha_cost
//! Measures CPU-backed RGBA copy plus exact transparent pixel detection.
//! Compares the legacy reduction, a block reduction and a fused copy.
use std::hint::black_box;
use std::time::Instant;

#[inline(never)]
fn bytes(src: &[u8], dst: &mut [u8]) -> bool {
    dst.copy_from_slice(src);
    dst.chunks_exact(4)
        .fold(255u8, |mask, pixel| mask & pixel[3])
        == 255
}
#[inline(never)]
fn blocks(src: &[u8], dst: &mut [u8]) -> bool {
    dst.copy_from_slice(src);
    let mut groups = dst.chunks_exact(16);
    let mask = groups.by_ref().fold(u128::MAX, |value, group| {
        value & u128::from_le_bytes(group.try_into().unwrap())
    });
    const A: u128 = 0xff000000_ff000000_ff000000_ff000000;
    mask & A == A
        && groups
            .remainder()
            .chunks_exact(4)
            .all(|pixel| pixel[3] == 255)
}
#[inline(never)]
fn fused(src: &[u8], dst: &mut [u8]) -> bool {
    let mut groups = src.chunks_exact(16);
    let mut writes = dst.chunks_exact_mut(16);
    let mut mask = [255u8; 16];
    for (group, to) in groups.by_ref().zip(writes.by_ref()) {
        to.copy_from_slice(group);
        for i in 0..16 {
            mask[i] &= group[i];
        }
    }
    writes.into_remainder().copy_from_slice(groups.remainder());
    mask.iter().skip(3).step_by(4).all(|&a| a == 255)
        && groups
            .remainder()
            .chunks_exact(4)
            .all(|pixel| pixel[3] == 255)
}
#[inline(never)]
fn bare(src: &[u8], dst: &mut [u8]) -> bool {
    dst.copy_from_slice(src);
    true
}

fn main() {
    type Method = fn(&[u8], &mut [u8]) -> bool;
    let ways: [(&str, Method); 4] = [
        ("bare", bare),
        ("bytes", bytes),
        ("blocks", blocks),
        ("fused", fused),
    ];
    for n in 1..131 {
        for index in 0..n {
            let mut frame = vec![255; n * 4];
            frame[index * 4 + 3] = 254;
            let mut dest = vec![0; n * 4];
            for &(_, method) in &ways[1..] {
                assert!(!method(&frame, &mut dest));
                assert_eq!(frame, dest);
            }
        }
    }
    println!("width,pass,method,median_us,p95_us");
    for w in [960, 1920, 3840] {
        let size = 4 * w * w * 9 / 16;
        let src = vec![255u8; size];
        let mut dst = vec![0u8; size];
        for pass in 0..2 {
            for i in 0..4 {
                let (label, method) = ways[if pass == 0 { i } else { 3 - i }];
                let mut rates = Vec::new();
                for n in 0..55 {
                    let start = Instant::now();
                    assert!(black_box(method)(black_box(&src), black_box(&mut dst)));
                    if n >= 5 {
                        rates.push(start.elapsed().as_micros());
                    }
                }
                rates.sort();
                println!("{w},{pass},{label},{},{}", rates[24], rates[47]);
            }
        }
    }
}
