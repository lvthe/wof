fn main() {
    if std::env::var_os("CARGO_CFG_WINDOWS").is_some() {
        let mut res = winresource::WindowsResource::new();
        // Gia lap version resource cua Wof_x64.exe (packer de lai "zlib 1.2.3")
        res.set("FileDescription", "zlib data compression library");
        res.set("FileVersion", "1.2.3");
        res.set("ProductVersion", "1.2.3");
        res.set("OriginalFilename", "zlib1.dll");
        res.set("ProductName", "zlib");
        if let Err(e) = res.compile() {
            println!("cargo:warning=khong build duoc resource: {e}");
        }
    }
}
