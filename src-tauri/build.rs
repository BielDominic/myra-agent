// Identidade oficial: a logo e FIXA e versionada no repositorio
// (assets/brand/manifest.json lista os assets fixos, derivados uma
// unica vez da imagem enviada pelo fundador). Nao ha gerador de
// logotipo: o build nunca gera nem redesenha logo; apenas bloqueia
// se os icones fixos faltarem, para nunca embutir placeholder,
// Tauri, Python ou identidade antiga.
fn main() {
    for icone in ["icons/icon.ico", "icons/icon.icns", "icons/icon.png"] {
        let ok = std::fs::metadata(icone)
            .map(|m| m.is_file() && m.len() > 0)
            .unwrap_or(false);
        if !ok {
            panic!(
                "Icone fixo da logo oficial ausente: {icone}. \
                 A logo e fixa e versionada (assets/brand/); \
                 restaure o arquivo do repositorio. \
                 Nunca usar icone generico/antigo."
            );
        }
        println!("cargo:rerun-if-changed={icone}");
    }
    println!("cargo:rerun-if-changed=../assets/brand/manifest.json");
    tauri_build::build()
}
