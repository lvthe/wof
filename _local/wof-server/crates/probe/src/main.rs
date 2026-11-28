//! probe.exe — ghi lai command line ma launcher truyen cho game.
//!
//! Dat canh `Wof.exe` va cho launcher chay no (qua `ExecuteName` trong welcome.json).
//! Ghi ra `probe.log` canh executable.

use std::io::Write;

fn main() {
    let exe = std::env::current_exe().unwrap_or_default();
    let dir = exe.parent().map(|p| p.to_path_buf()).unwrap_or_default();
    let log = dir.join("probe.log");
    let cwd = std::env::current_dir().map(|p| p.display().to_string()).unwrap_or_default();
    let args: Vec<String> = std::env::args_os().map(|a| a.to_string_lossy().into_owned()).collect();
    let line = format!(
        "cwd={cwd}\nexe={}\nargc={}\nargs={:?}\nraw={}\n\n",
        exe.display(),
        args.len(),
        args,
        args.join(" ")
    );
    let _ = std::fs::OpenOptions::new().create(true).append(true).open(&log).and_then(|mut f| f.write_all(line.as_bytes()));
    // giu process song ngan de launcher khong coi la loi
    std::thread::sleep(std::time::Duration::from_secs(2));
}
