//! With `--features blood`: build ../blood/cut with the Blood compiler ($BLOOD, or `blood` on the PATH) and link it in.
//! Without it (the default) this does nothing, and no Blood compiler is needed.
use std::{env, path::Path, process::Command};

fn main() {
    println!("cargo:rerun-if-changed=build.rs");
    if env::var_os("CARGO_FEATURE_BLOOD").is_none() {
        return;
    }
    let work = Path::new(&env::var("CARGO_MANIFEST_DIR").unwrap()).join("../blood");
    let out = env::var("OUT_DIR").unwrap();
    for f in ["workspace.blood", "cut/package.blood", "cut/cut.blood"] {
        println!("cargo:rerun-if-changed={}", work.join(f).display());
    }
    println!("cargo:rerun-if-env-changed=BLOOD");
    let blood = env::var("BLOOD").unwrap_or_else(|_| "blood".into());
    let ok = Command::new(&blood).current_dir(&work)
        .args(["build", "cut", "--release", "--emit", "staticlib", "-o", &format!("{out}/libcut.a")])
        .status().unwrap_or_else(|e| panic!("{blood}: {e} (set BLOOD to the compiler, docs/blood-port.md)"));
    assert!(ok.success(), "{blood} build cut failed");
    println!("cargo:rustc-link-search=native={out}");
    println!("cargo:rustc-link-lib=static=cut");
}
