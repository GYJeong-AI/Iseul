//! The C shim uses the target's own GstVideoFrame layout. No network in builds.
use std::{env, path::PathBuf, process::Command};

fn main() {
    println!("cargo:rerun-if-changed=src/player.c");
    for var in ["CC", "PKG_CONFIG_PATH", "PKG_CONFIG_SYSROOT_DIR"] {
        println!("cargo:rerun-if-env-changed={var}");
    }
    let obj = PathBuf::from(env::var_os("OUT_DIR").unwrap()).join("player.o");
    let config = Command::new("pkg-config")
        .args(["--cflags", "gstreamer-video-1.0", "gstreamer-app-1.0"])
        .output()
        .expect("pkg-config is required for GStreamer");
    assert!(
        config.status.success(),
        "Install the GStreamer core and base plugin development packages"
    );
    let compiled = Command::new(env::var_os("CC").unwrap_or_else(|| "cc".into()))
        .args([
            "-std=c11",
            "-D_GNU_SOURCE",
            "-O3",
            "-fPIC",
            "-Wall",
            "-Wextra",
            "-Werror",
        ])
        .args(
            std::str::from_utf8(&config.stdout)
                .unwrap()
                .split_whitespace(),
        )
        .args(["-c", "src/player.c", "-o"])
        .arg(&obj)
        .status()
        .expect("C compiler unavailable");
    assert!(compiled.success());
    println!("cargo:rustc-link-arg={}", obj.display());
    for lib in [
        "gstapp-1.0",
        "gstvideo-1.0",
        "gstreamer-1.0",
        "gobject-2.0",
        "glib-2.0",
    ] {
        println!("cargo:rustc-link-arg=-l:lib{lib}.so.0");
    }
}
