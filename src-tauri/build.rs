// Identidade oficial: bloqueia build com icone velho/generico.
// O selo icons/.myra-brand.json e gravado por
// scripts/gerar_icones.py a partir da fonte unica versionada
// (assets/brand/, hash no manifesto). Se o selo faltar ou divergir,
// o build tenta regenerar os icones da fonte oficial; se nao
// conseguir, falha com instrucao clara — nunca embute placeholder,
// Tauri, Python ou a identidade antiga.
fn selo_ok(esperado: &str) -> bool {
    let selo = std::fs::read_to_string("icons/.myra-brand.json").unwrap_or_default();
    extrair(&selo, "\"source_sha256\"").unwrap_or_default() == esperado
}

fn main() {
    let manifest = std::fs::read_to_string("../assets/brand/manifest.json")
        .expect("assets/brand/manifest.json ausente: identidade oficial nao encontrada");
    let esperado = extrair(&manifest, "\"sha256\"")
        .expect("manifesto da identidade sem sha256");
    if !selo_ok(&esperado) {
        // Regenera da fonte unica oficial (CI, clone limpo, update).
        for python in ["python", "python3", "py"] {
            let _ = std::process::Command::new(python)
                .args(["../scripts/gerar_icones.py"])
                .status();
            if selo_ok(&esperado) {
                break;
            }
        }
    }
    if !selo_ok(&esperado) {
        panic!(
            "Icones nao derivam da logo oficial atual. Rode: \
             python scripts/gerar_icones.py (fonte unica em assets/brand/) \
             e compile de novo. Nunca usar icone generico/antigo."
        );
    }
    println!("cargo:rerun-if-changed=icons/.myra-brand.json");
    println!("cargo:rerun-if-changed=../assets/brand/manifest.json");
    tauri_build::build()
}

fn extrair(texto: &str, chave: &str) -> Option<String> {
    let pos = texto.find(chave)? + chave.len();
    let resto = &texto[pos..];
    let ini = resto.find('"')? + 1;
    let fim = resto[ini..].find('"')? + ini;
    Some(resto[ini..fim].to_string())
}
